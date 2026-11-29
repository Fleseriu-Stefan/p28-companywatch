import httpx
import pytest

from app.etl.source import SOURCES


@pytest.mark.parametrize(
    ("etag", "size", "checksum", "network_error", "expected"),
    [
        ('"original"', 695782068, "a" * 64, False, "unchanged"),
        ('"new"', 695782068, "a" * 64, False, "changed"),
        ('"original"', 695782069, "a" * 64, False, "changed"),
        ('"original"', 695782068, "b" * 64, False, "changed"),
        ('"original"', 695782068, "a" * 64, True, "error"),
    ],
)
def test_catalog_check_uses_validators_without_fetching_csv(
    etag, size, checksum, network_error, expected
):
    from app.etl.source_check import check_source

    source = SOURCES["2026-10-19"]
    requests = []
    baseline = {"etag": '"original"', "size": source.size, "hash": "a" * 64}

    def fake_catalog(request):
        requests.append(request)
        if request.url.path == "/api/3/action/package_show":
            assert request.method == "GET"
            assert request.url.params["id"] == source.package_id
            if network_error:
                raise httpx.ConnectError("synthetic connection failure")
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "result": {
                        "id": source.package_id,
                        "resources": [{"id": source.resource_id, "size": size, "hash": checksum}],
                    },
                },
            )
        assert request.method == "HEAD"
        assert str(request.url) == source.url
        return httpx.Response(200, headers={"ETag": etag})

    with httpx.Client(transport=httpx.MockTransport(fake_catalog)) as client:
        status, validators = check_source(client, source, baseline)

    assert status == expected
    assert [request.method for request in requests] == (["GET"] if network_error else ["GET", "HEAD"])
    if network_error:
        assert validators == baseline
    else:
        assert validators == {"etag": etag, "size": size, "hash": checksum}
