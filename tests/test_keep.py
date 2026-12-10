import json

import gkeepapi

from gemini_client import StructuredNote
from keep_client import KeepWriter


class FakeKeep(gkeepapi.Keep):
    """Prawdziwy obiekt gkeepapi, tylko bez sieci."""
    syncs = 0

    def authenticate(self, email, master_token, state=None, sync=True, device_id=None):
        self.auth_args = (email, master_token, device_id)
        if state is not None:
            self.restore(state)

    def sync(self, resync=False):
        FakeKeep.syncs += 1
        self._keep_version = "v1"
        for node in self.all():
            node._dirty = False


def test_save_list_with_labels(monkeypatch, tmp_path):
    monkeypatch.setattr(gkeepapi, "Keep", FakeKeep)
    FakeKeep.syncs = 0
    state = tmp_path / "state.json"
    writer = KeepWriter("me@gmail.com", "aas_et/x", "dev", default_label="Alexa",
                        state_file=str(state))
    note = StructuredNote(title="Zakupy", items=["Mleko", "Jajka"], is_list=True,
                          labels=["zakupy"])
    node_id = writer.save(note)

    keep = writer._keep
    node = keep.get(node_id)
    assert node.title == "Zakupy"
    assert [i.text for i in node.items] == ["Mleko", "Jajka"]
    assert {l.name for l in node.labels.all()} == {"Alexa", "zakupy"}
    assert FakeKeep.syncs == 2  # wstępna (etykiety) + wysłanie notatki
    assert json.loads(state.read_text())["keep_version"] == "v1"

    # Drugie wywołanie: stan już jest, jedna synchronizacja, etykiety bez duplikatów.
    writer.save(StructuredNote(title="Inna", text="tekst", labels=["zakupy"]))
    assert FakeKeep.syncs == 3
    assert sorted(l.name for l in keep.labels()) == ["Alexa", "zakupy"]


def test_state_restored_on_cold_start(monkeypatch, tmp_path):
    monkeypatch.setattr(gkeepapi, "Keep", FakeKeep)
    state = tmp_path / "state.json"
    KeepWriter("e", "t", "d", state_file=str(state)).save(StructuredNote(title="A", text="a"))
    FakeKeep.syncs = 0
    writer = KeepWriter("e", "t", "d", default_label="L", state_file=str(state))
    writer.save(StructuredNote(title="B", text="b"))
    assert FakeKeep.syncs == 1  # wersja z pliku -> bez dodatkowej synchronizacji
    assert {n.title for n in writer._keep.all()} == {"A", "B"}
