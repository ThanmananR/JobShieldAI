import gzip
import json

import pytest

from app.services.safe_fetch import MAX_BYTES, _decode_response, _oracle_job_id, _oracle_listing_text, _public_target


def test_public_fetch_blocks_loopback_and_private_addresses():
    with pytest.raises(ValueError, match="Private or reserved"):
        _public_target("http://127.0.0.1/private")
    with pytest.raises(ValueError, match="Private or reserved"):
        _public_target("http://10.0.0.1/internal")


def test_public_fetch_decodes_compressed_text_within_bound():
    payload = gzip.compress(b"Company careers listing")
    assert _decode_response(payload, "gzip", "utf-8") == "Company careers listing"


def test_public_fetch_rejects_binary_and_unsupported_encodings():
    with pytest.raises(ValueError, match="binary data"):
        _decode_response(b"company\x00careers", "identity", "utf-8")
    with pytest.raises(ValueError, match="unsupported content encoding"):
        _decode_response(b"text", "br", "utf-8")


def test_public_fetch_rejects_decompression_bombs():
    payload = gzip.compress(b"x" * (MAX_BYTES * 4))
    with pytest.raises(ValueError, match="exceeds the 2 MB response limit"):
        _decode_response(payload, "gzip", "utf-8")


@pytest.mark.parametrize(("url", "job_id"), [
    ("https://careers.oracle.com/en/sites/jobsearch/job/352946", "352946"),
    ("https://careers.oracle.com/en/sites/jobsearch/job/353801/", "353801"),
    ("https://careers.oracle.com/en/sites/jobsearch/job/352946/apply/email", "352946"),
])
def test_oracle_client_rendered_listing_url_ids_are_recognized(url, job_id):
    assert _oracle_job_id(url) == job_id


def test_oracle_listing_adapter_requires_exact_id_and_extracts_official_fields():
    payload = json.dumps({"items": [{"Id": "352946", "Title": "Software Developer Engineer",
        "PrimaryLocation": "BENGALURU, KARNATAKA, India", "ExternalPostedStartDate": "2026-12-05T01:54:24+00:00",
        "ExternalDescriptionStr": "<p>Build reliable systems.</p>",
        "ExternalResponsibilitiesStr": "<ul><li>Test software.</li></ul>",
        "requisitionFlexFields": [{"Prompt":"Years", "Value":"0 to 2+ years"}]}]})
    text = _oracle_listing_text(payload, "352946")
    assert "Job Title: Software Developer Engineer" in text
    assert "Job ID: 352946" in text
    assert "BENGALURU, KARNATAKA, India" in text
    assert "Experience: 0 to 2+ years" in text
    assert "Build reliable systems." in text and "Test software." in text
    assert _oracle_listing_text(payload, "353801") is None
