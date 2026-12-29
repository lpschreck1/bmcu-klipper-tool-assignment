"""Settings tests: kept in OrcaSlicer's plugin config, moved in from older versions, merged
with edits from the Config page. Run: python -m unittest discover -s tests"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fake_orca  # noqa: E402  (installs the stand-in `orca` module)

PLUGIN = os.path.join(os.path.dirname(HERE), 'bmcu_klipper_plugin.py')
TITLE = 'BMCU-Klipper Tool Assignment'
LEGACY = {'bedLevel': False, 'endMode': 'KEEP', 'current': '10.0.0.5', 'printers': [
    {'name': 'U1a', 'host': '10.0.0.5', 'keepSpares': True,
     'tools': [{'tool': 4, 'head': 0, 'source': 'bmcu', 'color': '#FF0000', 'slot': 1}]},
    {'name': 'U1b', 'host': '10.0.0.6', 'tools': []}]}


class PluginTest(unittest.TestCase):
    """Each test gets a fresh OrcaSlicer data folder with the plugin installed in it."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.plugdir = os.path.join(self.root, 'orca_plugins', 'bmcu_klipper_plugin.py')
        os.makedirs(self.plugdir)
        shutil.copy(PLUGIN, self.plugdir)
        fake_orca.Cap.store.clear()

    def tearDown(self):
        shutil.rmtree(self.root, True)

    def load(self):
        """Import the plugin and give it its capability, as OrcaSlicer's on_load does."""
        spec = importlib.util.spec_from_file_location('plug', os.path.join(self.plugdir, 'bmcu_klipper_plugin.py'))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.cap = m.BmcuToolAssignment()
        m.CAP['c'] = self.cap
        self.m = m
        return m

    def stored(self):
        return fake_orca.Cap.store.get(TITLE, {})

    def write(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f)


class Migration(PluginTest):
    def test_old_settings_file_is_moved_into_orca_config(self):
        self.write(os.path.join(self.plugdir, 'bmcu_klipper_remap.settings.json'), LEGACY)
        fake_orca.Cap.store[TITLE] = {'add_to_process_profiles': False}   # set in Config by 1.2.x
        m = self.load()
        self.assertEqual(m.saved_printer_urls(), ['http://10.0.0.5', 'http://10.0.0.6'])
        m.load_settings()
        st = self.stored()
        self.assertEqual(st['schema'], 1)
        self.assertEqual([p['host'] for p in st['printers']], ['10.0.0.5', '10.0.0.6'])
        self.assertTrue(st['printers'][0]['keepSpares'])
        self.assertEqual((st['bedLevel'], st['endMode'], st['add_to_process_profiles']), (False, 'KEEP', False))
        files = os.listdir(self.plugdir)
        self.assertIn('bmcu_klipper_remap.settings.json.migrated', files)
        self.assertNotIn('bmcu_klipper_remap.settings.json', files)

    def test_new_install_takes_another_installs_config(self):
        # e.g. the OrcaCloud copy replacing a local one: Orca keys their configs separately
        self.write(os.path.join(self.root, 'orca_plugins', 'config.json'), {'config': [
            {'capability': TITLE, 'plugin_key': 'bmcu_klipper_plugin', 'plugin_version': '1.3.0',
             'cap_config': dict(LEGACY, schema=1)},
            {'capability': TITLE, 'plugin_key': 'other;uuid', 'plugin_version': '1.3.1', 'cap_config': {}}]})
        m = self.load()
        m.load_settings()
        self.assertEqual([p['name'] for p in self.stored()['printers']], ['U1a', 'U1b'])
        self.assertEqual(self.stored()['endMode'], 'KEEP')

    def test_fresh_install_saves_nothing_until_a_printer_is_added(self):
        m = self.load()
        m.load_settings()
        self.assertEqual(self.stored(), {})
        self.assertEqual(m.saved_printer_urls(), [])
        m.add_printer('10.0.0.9', [], 'U1c')
        self.assertEqual([p['host'] for p in self.stored()['printers']], ['10.0.0.9'])

    def test_file_left_in_folder_wins_over_config_saved_without_printers(self):
        self.write(os.path.join(self.plugdir, 'bmcu_klipper_remap.settings.json'), LEGACY)
        fake_orca.Cap.store[TITLE] = dict(self.load().default_config(), timelapse=True)  # Config page saved first
        m = self.m
        m.load_settings()
        self.assertEqual(len(self.stored()['printers']), 2)
        self.assertTrue(self.stored()['timelapse'])     # the option saved on the page is kept


class Saving(PluginTest):
    def setUp(self):
        super().setUp()
        fake_orca.Cap.store[TITLE] = dict(LEGACY, schema=1)
        self.load().load_settings()

    def test_add_switch_remove(self):
        m = self.m
        m.add_printer('10.0.0.9', [], 'U1c')
        self.assertEqual(self.stored()['current'], '10.0.0.9')
        m.remove_printer(0)
        m.load_settings()
        self.assertEqual([p['host'] for p in m.PRINTERS], ['10.0.0.6', '10.0.0.9'])
        self.assertEqual(m.SETTINGS['endMode'], 'KEEP')

    def test_config_page_edits_are_merged_not_overwritten(self):
        m = self.m
        page = json.loads(json.dumps(self.stored()))     # the Config page saves while a window is open
        page['timelapse'] = True
        page['printers'][1]['name'] = 'Renamed'
        page['printers'] = [p for p in page['printers'] if p['host'] != '10.0.0.5']   # Forget U1a
        fake_orca.Cap.store[TITLE] = page
        m.SETTINGS['bedLevel'] = True                     # meanwhile the plugin changes something itself
        m.add_printer('10.0.0.9', [], 'U1c')
        st = self.stored()
        self.assertTrue(st['timelapse'])
        self.assertTrue(st['bedLevel'])
        self.assertEqual({p['host']: p['name'] for p in st['printers']}, {'10.0.0.6': 'Renamed', '10.0.0.9': 'U1c'})
        self.assertEqual(st['current'], '10.0.0.9')
        self.assertEqual([p['host'] for p in m.PRINTERS], ['10.0.0.6', '10.0.0.9'])   # memory follows

    def test_find_printer_matches_print_host(self):
        m = self.m
        self.assertEqual(m.find_printer('http://10.0.0.6/'), 1)
        self.assertEqual(m.find_printer('u1a'), 0)
        self.assertEqual(m.find_printer('10.0.0.7'), -1)
        self.assertEqual(m.find_printer(''), -1)


class Pages(PluginTest):
    def test_header(self):
        with open(PLUGIN, encoding='utf-8') as f:
            head = f.read(2000)
        self.assertRegex(head, r'# version = "\d+\.\d+\.\d+"')
        self.assertNotIn('# type =', head)      # OrcaSlicer derives types from the capabilities

    def test_config_page_script(self):
        """Run the Config page's script in node against a stub DOM and Orca bridge."""
        m = self.load()
        html = self.cap.get_config_ui()
        self.assertIn('orca.saveConfig', html)
        self.assertIn(TITLE, m.BmcuPanelScript().get_config_ui())
        node = shutil.which('node')
        if not node:
            self.skipTest('node is not installed')
        js = os.path.join(self.root, 'page.js')
        with open(js, 'w', encoding='utf-8') as f:
            f.write(re.search(r'<script>(.*)</script>', html, re.S).group(1))
        cfg = os.path.join(self.root, 'cfg.json')
        self.write(cfg, dict(LEGACY, schema=1))
        for scope in ('global', 'preset'):
            r = subprocess.run([node, os.path.join(HERE, 'config_page.test.js'), js, cfg, scope],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
