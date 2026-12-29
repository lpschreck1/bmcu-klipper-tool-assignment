"""Print time estimate: swap costs measured on a real U1 (2026-12-27 to 12-29), checked
against what two finished prints took. Run: python -m unittest discover -s tests"""
import importlib.util
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fake_orca  # noqa: E402,F401  (installs the stand-in `orca` module)

spec = importlib.util.spec_from_file_location(
    'plug_timing', os.path.join(os.path.dirname(HERE), 'bmcu_klipper_plugin.py'))
plug = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plug)

HEAD_OF = {0: 1, 2: 3, 4: 3, 5: 3, 6: 4, 7: 4}      # BMCU T4/T5 on head 3, T6/T7 on head 4


class TimingTest(unittest.TestCase):
    def plan(self, seq, orca):
        n = len(seq)
        body = ['; estimated printing time (normal mode) = %s' % orca]
        for i, t in enumerate(seq):
            body += ['M73 P%d R0' % (100 * i // n), 'T%d' % t, 'G1 X1 E1']
        body += ['M73 P100 R0', '; machine_tool_change_time = 5',
                 '; filament used [mm] = ' + ', '.join('10' if t in seq else '0' for t in range(8)),
                 '; filament_type = ' + ';'.join(['PLA'] * 8),
                 '; filament_colour = ' + ';'.join(['#000000'] * 8)]
        fd, path = tempfile.mkstemp('.gcode')
        self.addCleanup(os.remove, path)
        with os.fdopen(fd, 'w') as f:
            f.write('\n'.join(body))
        job = plug.Job(path)
        job.analyse()
        plan = object.__new__(plug.Plan)
        plan.job = job
        plan.head_of = HEAD_OF
        plan.tool_rec = {t: {'tool': t, 'source': 'bmcu' if t > 3 else 'stock'} for t in HEAD_OF}
        plan.max_tool = 7
        return plan, list(job.used)

    def extra(self, seq):
        """Seconds the plan adds to what the moves alone take."""
        plan, tools = self.plan(seq, '1h 0m 0s')
        return plan.print_seconds(tools) - (3600 - 5 * (len(seq) - 1))

    def test_cost_of_each_kind_of_change(self):
        self.assertEqual(self.extra([4, 6, 4]), 10)                 # both heads keep their filament
        self.assertEqual(self.extra([4, 6, 5]), 5 + 74)             # T4 -> T5 in the background
        self.assertEqual(self.extra([4, 5]), 72)                    # on the head that's printing
        self.assertEqual(self.extra([4, 6, 2]), 5 + 74 + 36)        # head 3 goes to its stock feeder

    def test_estimate_matches_finished_prints(self):
        # (tool order, Orca's estimate, minutes from first layer to last on the printer)
        for seq, orca, real in (
                (([4, 6, 5, 7] * 8)[:30], '52m 44s', 85.3),
                ([4, 5, 6, 5, 6, 7, 6, 4, 7, 4, 7, 4], '47m 18s', 52.9)):
            plan, tools = self.plan(seq, orca)
            self.assertAlmostEqual(plan.print_seconds(tools) / 60.0, real, delta=1.0)

    def test_file_header_and_progress_lines_agree(self):
        plan, tools = self.plan(([4, 6, 5, 7] * 8)[:30], '52m 44s')
        text = plug.rewrite(plan.job, plan, tools, 0)[0]
        self.assertIn('(normal mode) = 1h 24m 56s', text)
        left = [int(r) for r in re.findall(r'(?m)^M73 P\d+ R(\d+)', text)]
        self.assertEqual((left[0], left[-1]), (85, 0))
        self.assertEqual(left, sorted(left, reverse=True))


if __name__ == '__main__':
    unittest.main()
