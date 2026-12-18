import io

import pytest


@pytest.mark.parametrize("count", [1000, 1001])
def test_account_archive_export_respects_import_limits(count):
    from neurostudio.account_data import export_account, _read_archive
    from neurostudio.core.templates import template

    project = template("iris_rf").model_dump()

    class Store:
        def snapshot(self):
            return [dict(id=f"p{i}", project=project) for i in range(count)], {}

    if count == 1001:
        with pytest.raises(ValueError, match="ACCOUNT_ARCHIVE_LIMIT"):
            export_account(Store())
    else:
        response = export_account(Store())
        import asyncio

        async def read():
            return b"".join([chunk async for chunk in response.body_iterator])

        content = asyncio.run(read())
        projects, progress = _read_archive(io.BytesIO(content))
        assert len(projects) == count and progress == {}
        asyncio.run(response.background())


@pytest.mark.parametrize("extra", [0, 1])
def test_account_export_size_boundary(tmp_path, monkeypatch, extra):
    import asyncio
    from neurostudio import account_data
    from neurostudio.core.templates import template
    from zipfile import ZipFile
    from neurostudio.util import canonical

    projects = [dict(id="one", project=template("iris_rf").model_dump())]
    progress = {}

    class Store:
        def snapshot(self):
            return projects, progress

    overhead = (
        len(canonical({"format": account_data.FORMAT, "projects": 1}).encode())
        + len(canonical(progress).encode())
        + len(canonical(projects[0]["project"]).encode())
    )
    monkeypatch.setattr(account_data, "README", "x" * (64 * 1024**2 - overhead + extra))
    if extra:
        with pytest.raises(ValueError, match="ACCOUNT_ARCHIVE_LIMIT"):
            account_data.export_account(Store())
    else:
        response = account_data.export_account(Store())

        async def read():
            return b"".join([part async for part in response.body_iterator])

        content = asyncio.run(read())
        with ZipFile(io.BytesIO(content)) as z:
            assert sum(i.file_size for i in z.infolist()) == 64 * 1024**2
        restored, restored_progress = account_data._read_archive(io.BytesIO(content))
        assert len(restored) == 1 and restored_progress == progress
        asyncio.run(response.background())
    assert len(projects) == 1 and progress == {}
