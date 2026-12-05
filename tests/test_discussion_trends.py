"""M7 treats dated discussion reports as evidence, not product activity."""

from datetime import UTC, date, datetime
from unittest import TestCase

import numpy as np

from contracts.trends import DiscussionObservation, SourceMembership, TrendsQuery
from services.trends.gaps import collect_signals, distinct_supports, included
from services.trends.models import Card, Membership
from tests.test_trends import record


class DiscussionTrendsTests(TestCase):
    def observation(self, card_id, number, origin, month):
        return DiscussionObservation.model_validate({
            "record_id": f"github:issue:fixture/project#{number}",
            "published_at": datetime(2026, month, 1, tzinfo=UTC),
            "evidence": {"evidence_id": f"ev_discussion_{number}", "card_id": card_id,
                         "quote": "I struggled to export invoices into my spreadsheet.",
                         "source": "github", "url": f"https://github.com/fixture/project/issues/{number}",
                         "independent_source_id": origin},
        })

    def test_discussion_dates_and_reviewed_origins_are_preserved(self):
        cards = []
        for number in (1, 2):
            item = record(number, "A budget tool tracks household expenses and accounting.")
            membership = SourceMembership.model_validate(item.model_dump(exclude={"embedding"}))
            membership.discussions.append(self.observation(item.card_id, number, "same-origin", 10))
            cards.append(Card(card_id=item.card_id, name=item.name, tags=item.tags, records=[membership],
                              membership=Membership(niche_id="budget", status="assigned", similarity=0.8)))
        signals = collect_signals(cards, {card.card_id: np.ones(384) for card in cards})
        discussion = [s.citation for s in signals if s.topic == "data export and portability"
                      and s.citation.evidence.evidence_id.startswith("ev_discussion_")]
        self.assertEqual(len(discussion), 2)
        self.assertEqual(len(distinct_supports(discussion)), 1)
        self.assertTrue(all(included(x, TrendsQuery(from_month=date(2026, 10, 1)), date(2026, 12, 5))
                            for x in discussion))
        self.assertTrue(all(not included(x, TrendsQuery(from_month=date(2026, 11, 1)), date(2026, 12, 5))
                            for x in discussion))
