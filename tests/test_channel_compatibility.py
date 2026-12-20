from pathlib import Path
from unittest import TestCase

from signallab_pc.tool_catalog import ENTRIES,DETAILS_BY_KEY


class ChannelCompatibility(TestCase):
    def test_each_selectable_variant_has_one_documented_channel_contract(self):
        path=Path(__file__).resolve().parents[1]/'docs/engineering/phase_12/CHANNEL_COMPATIBILITY.md'
        contracts={}
        for line in path.read_text(encoding='utf8').splitlines():
            cells=[c.strip() for c in line.strip('|').split('|')]
            if len(cells)!=3 or cells[0] not in set('ABCDE'):
                continue
            for key in cells[-1].split():
                self.assertNotIn(key,contracts)
                contracts[key]=cells[0]
        choices={key for tool in ENTRIES for key,_ in tool['variants']}
        self.assertEqual(choices,set(DETAILS_BY_KEY))
        self.assertEqual(set(contracts),{f'{panel}:{operation}' for panel,operation in choices})
