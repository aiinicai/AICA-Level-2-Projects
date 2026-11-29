import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import pytest


@pytest.fixture(scope="session")
def world():
    from cfo_system.loader_all import load_sample_world
    w, msgs = load_sample_world()
    assert w is not None, msgs
    return w


@pytest.fixture(scope="session")
def review(world):
    from cfo_system.agents.supervisor import Supervisor
    return Supervisor(world).run("")
