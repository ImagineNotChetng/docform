import io
import zipfile

from docform import DocxTemplate


def test_replacement_copies_other_members_in_bounded_reads(tmp_path, monkeypatch):
    source = tmp_path / "source.docx"
    output = io.BytesIO()
    kept_name = "word/media/figure.bin"
    kept = bytes(range(256)) * 4096
    info = zipfile.ZipInfo(kept_name, (2020, 1, 2, 3, 4, 6))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.comment = b"figure"
    info.external_attr = 0o100644 << 16
    # Exercise the ordinary ZIP64 write path with a small fixture.
    monkeypatch.setattr(zipfile, "ZIP64_LIMIT", len(kept) // 2)
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr(info, kept)
        archive.writestr("word/embeddings/replaced.bin", b"old")
        archive.writestr("word/empty.bin", b"")

    read_sizes = []
    read = zipfile.ZipExtFile.read

    def tracked_read(member, size=-1):
        if member.name == kept_name:
            read_sizes.append(size)
        return read(member, size)

    tpl = DocxTemplate(source)
    replacement = tmp_path / "replacement.bin"
    replacement.write_bytes(b"replacement")
    tpl.replace_zipname("word/embeddings/replaced.bin", replacement)
    with monkeypatch.context() as patch:
        patch.setattr(zipfile.ZipExtFile, "read", tracked_read)
        tpl._replace_zip_entries(source, output)

    assert read_sizes and all(0 < size < len(kept) for size in read_sizes)
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == [kept_name, "word/embeddings/replaced.bin", "word/empty.bin"]
        assert archive.read("word/embeddings/replaced.bin") == b"replacement"
        assert archive.read("word/empty.bin") == b""
        assert archive.read(kept_name) == kept
        copied = archive.getinfo(kept_name)
        assert copied.date_time == info.date_time
        assert copied.compress_type == info.compress_type
        assert copied.comment == info.comment
        assert copied.external_attr == info.external_attr
