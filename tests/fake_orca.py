"""A stand-in for OrcaSlicer's built-in `orca` module, just enough to import the plugin and
exercise its settings code outside OrcaSlicer. Capability config is kept in Cap.store."""
import json
import sys
import types


class Cap:
    store = {}

    def get_config(self):
        return json.dumps(Cap.store.get(self.get_name(), {}))

    def save_config(self, s):
        Cap.store[self.get_name()] = json.loads(s)
        return True


class NS(types.SimpleNamespace):
    """Any attribute or call returns another NS, so unused API surface just works."""

    def __getattr__(self, k):
        return NS()

    def __call__(self, *a, **k):
        return NS()


orca = NS()
orca.slicing = NS(SlicingPipelineCapabilityBase=Cap, Step=NS(psGCodePostProcess=1))
orca.script = NS(ScriptPluginCapabilityBase=Cap)
orca.LifecycleEvent = types.SimpleNamespace(NewProject=1, ProjectOpened=2, ObjectAdded=3, PlateSelected=4,
                                            PresetSelected=5)
orca.plugin = lambda c: c
orca.base = object
orca.host = NS()
sys.modules['orca'] = orca
