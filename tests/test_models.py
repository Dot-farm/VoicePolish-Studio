import pytest

from voicepolish import models
from voicepolish.core import AppError
from voicepolish.models.base import NOT_INSTALLED, WORKING


def test_install_verify_and_delete(dfn):
    assert dfn.status == WORKING
    assert dfn.state()["test_reduction_db"] > 6


def test_tampered_binary_is_refused(dfn, tmp_path):
    original = dfn.binary.read_bytes()
    try:
        dfn.binary.write_bytes(original + b"x")
        with pytest.raises(AppError):
            dfn.verify()
        assert dfn.status != WORKING
    finally:
        dfn.binary.write_bytes(original)
        dfn.verify()


def test_missing_model_never_falls_back(wav, dfn):
    from voicepolish.audio import PRESETS
    from voicepolish.project import Project
    cv = models.get("frcrn_se_16k")
    cv.uninstall()
    assert cv.status == NOT_INSTALLED
    p = Project.create(wav)
    with pytest.raises(AppError):
        p.enhance(PRESETS["Natural Voice"], "frcrn_se_16k")
    assert not p.enhanced.exists()
