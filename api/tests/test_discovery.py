from discovery import _dedupe, _geoapify_record


def test_geoapify_record_keeps_public_business_details():
    feature = {
        "properties": {
            "name": "Example Studio",
            "categories": ["commercial", "commercial.services"],
            "formatted": "12 Main Road, Ikeja, Lagos",
            "website": "https://example.test",
            "datasource": {
                "raw": {
                    "osm_id": 12345,
                    "osm_type": "way",
                    "phone": "+2348000000000",
                    "email": "hello@example.test",
                }
            },
        }
    }
    result = _geoapify_record(feature)
    assert result["name"] == "Example Studio"
    assert result["public_contact"] == "hello@example.test"
    assert result["website"] == "https://example.test"
    assert result["source_url"].endswith("/way/12345")
    assert result["source_type"] == "local"


def test_local_deduplication_preserves_distinct_branches():
    records = [
        {"name": "Example Store", "location": "Ikeja", "website": "https://example.test", "source_type": "local"},
        {"name": "Example Store", "location": "Yaba", "website": "https://example.test", "source_type": "local"},
        {"name": "Example Store", "location": "Ikeja", "website": "https://example.test", "source_type": "local"},
    ]
    assert len(_dedupe(records)) == 2


def test_online_deduplication_collapses_multiple_pages_of_same_company():
    records = [
        {"name": "Example Ltd", "website": "https://www.example.test/about", "source_type": "online"},
        {"name": "Example Ltd", "website": "https://example.test/contact", "source_type": "online"},
    ]
    assert len(_dedupe(records)) == 1


def test_deduplication_discards_unnamed_records():
    assert _dedupe([{"name": "", "location": "Lagos", "source_type": "local"}]) == []
