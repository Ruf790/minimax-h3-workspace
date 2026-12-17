"""Scoped MiniMax H3 agent instructions; no LLM inference required."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent


class AcceleratedAgentTests(unittest.TestCase):
    def test_card_numbers_follow_manual_images_and_voice_is_not_promised(self):
        text = agent.system_prompt('H3 rules', 'refs', {'accelerated': True, 'duration': 10, 'steps': 2,
            'images': 3, 'manual_reference_count': 2,
            'image_refmodes': [{'name': 'Rider', 'what': 'motorcycle rider', 'features': 'black jacket', 'photo_count': 1}]})
        self.assertIn('@Rider: <Picture 3>', text)
        self.assertIn('голоса карточек в этом режиме НЕ передаются', text)
        self.assertIn('язык и точные слова реплик', text)
        self.assertIn('УСКОРЕННОЕ ВИДЕО MINIMAX H3', text)

    def test_other_modes_keep_their_existing_rules(self):
        text = agent.system_prompt('H3 rules', 'refs', {'duration': 10, 'images': 1})
        self.assertNotIn('УСКОРЕННОЕ ВИДЕО MINIMAX H3', text)

    def test_card_photos_are_not_counted_as_manual_inputs(self):
        text = agent.system_prompt('H3 rules', 'refs', {'accelerated': True, 'duration': 15, 'images': 2,
            'manual_reference_count': 0, 'image_refmodes': [{'name': 'Norman', 'photo_count': 2}]})
        self.assertIn('Ручных изображений: 0', text)
        self.assertIn('не пиши ни одного <Picture N>', text)


if __name__ == '__main__': unittest.main()
