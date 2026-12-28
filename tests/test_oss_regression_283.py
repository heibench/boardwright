from boardwright.cli import main


def test_near_requires_a_pad_on_both_parts(ldo_copy, capsys):
    for entry in [("C11", "U3.5", 3.0), ("C11.1", "U3", 3.0)]:
        (ldo_copy / "boardwright_spec.py").write_text(
            f'REVIEW = {{"near": [{entry!r}]}}\n', encoding="utf-8"
        )
        assert main(["existing", str(ldo_copy), "review"]) == 64
        err = capsys.readouterr().err
        assert f"REVIEW near: entry {entry!r}" in err
        assert "REF.PAD" in err
        assert "internal error" not in err
