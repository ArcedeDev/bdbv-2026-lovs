# SPDX-License-Identifier: Apache-2.0
"""Tests for source_ingest.py live source freshness checks."""
from __future__ import annotations

import contextlib
import io
import json
import unittest
import unittest.mock
import pathlib
import tempfile
import urllib.error

import source_ingest


_CDC_MAY_21 = b"""
<html><body>
<h1>Ebola Disease: Current Situation</h1>
<p>Bundibugyo virus outbreak.</p>
<p>May 21, 2026</p>
<ul>
<li>As of May 21, the DRC and Uganda Ministries of Health report the following:</li>
<li>A total of 575 suspected cases, 51 confirmed cases, and 148 suspected deaths.</li>
</ul>
</body></html>
"""

_CDC_CONTEXT_MAY_26 = b"""
<html><body>
<h1>Travel to the United States from Countries with Ebola Disease Outbreaks</h1>
<p>Updated May 26, 2026</p>
<p>This page describes 21-day monitoring for travelers from areas affected by the Bundibugyo virus outbreak.</p>
</body></html>
"""

_HDX_PACKAGE = b"""
{
  "success": true,
  "result": {
    "title": "Democratic Republic of Congo: Population and Mobility Estimates",
    "license_id": "cc-by",
    "license_title": "Creative Commons Attribution International (CC BY)",
    "metadata_modified": "2026-05-22T12:06:10.971226",
    "dataset_date": "[2020-03-01T00:00:00 TO 2026-03-31T23:59:59]",
    "resources": [
      {
        "id": "a29c006b-e958-4f2f-be13-bd4f12ef9318",
        "name": "DRC estimated residents",
        "format": "CSV",
        "last_modified": "2026-05-21T18:17:00.614392",
        "url": "https://data.humdata.org/example.csv"
      }
    ]
  }
}
"""

_DRC_MOH_GRAPHQL = b"""
{
  "data": {
    "epidemie": {
      "name": "Ebola bundibugyo 2026",
      "epidemiesFields": {
        "codeOms": "A98.4",
        "dateDebut": "2026-05-12T00:00:00+00:00",
        "statut": ["active"],
        "souche": "bundibugyo"
      },
      "rapportsHebdomandaires": {
        "edges": [
          {
            "node": {
              "slug": "sitrep-008",
              "title": "Sitrep/008",
              "reportsFields": {
                "dateRapportage": "2026-05-22T00:00:00+00:00",
                "datePublication": "2026-05-23T00:00:00+00:00",
                "pdfOfficiel": null,
                "situationProvince": [
                  {
                    "province": {
                      "nom": ["Sud-Kivu"],
                      "zoneSante": [
                        {"nom": "Miti Murhesa", "casConfirmes": 1, "casSuspects": 1, "deces": 1}
                      ]
                    }
                  }
                ]
              }
            }
          },
          {
            "node": {
              "slug": "sitrep-mve-n-007-mvb_17-2026",
              "title": "SitRep MVE N\\u00b0 007/MVB_17/2026",
              "reportsFields": {
                "dateRapportage": "2026-05-21T00:00:00+00:00",
                "datePublication": "2026-05-22T00:00:00+00:00",
                "pdfOfficiel": {
                  "node": {
                    "mediaItemUrl": "https://administration.sante.gouv.cd/wp-content/uploads/2026/05/SitRep_MVE_RDC_20260512-FDv2_IM.pdf"
                  }
                },
                "situationProvince": [
                  {
                    "province": {
                      "nom": ["Ituri"],
                      "zoneSante": [
                        {"nom": "Bunia", "casConfirmes": 15, "casSuspects": 166, "deces": 34}
                      ]
                    }
                  }
                ]
              }
            }
          }
        ]
      }
    }
  }
}
"""

_INRB_GITHUB_RELEASE = json.dumps({
    "tag_name": "build-2026-05-27-059661a",
    "name": "build-2026-05-27-059661a",
    "published_at": "2026-05-27T14:33:41Z",
    "html_url": "https://github.com/INRB-UMIE/Ebola_DRC_2026/releases/tag/build-2026-05-27-059661a",
    "body": "Updated INSP SitRep 12 for the Bundibugyo outbreak.",
    "assets": [
        {
            "name": "build-2026-05-27-059661a.tar.gz",
            "size": 10479588,
            "digest": "sha256:6d13fed81a6305c1d7ac12d53c86da40718d37470352c885b9f79a097ed7aaf9",
            "browser_download_url": "https://github.com/INRB-UMIE/Ebola_DRC_2026/releases/download/build-2026-05-27-059661a/build-2026-05-27-059661a.tar.gz",
        }
    ],
}).encode("utf-8")

_INSP_WP_POSTS = json.dumps([
    {
        "id": 24923,
        "date": "2026-06-02T10:12:00",
        "slug": "sitrep-mve-n-018-mvb-17-2026",
        "link": "https://insp.cd/sitrep-mve-n-018-mvb-17-2026/",
        "title": {"rendered": "SitRep MVE N\u00b0 018/MVB_17/2026"},
        "content": {"rendered": "<p>Situation du 1 juin 2026</p>"},
    }
]).encode("utf-8")

_INSP_WP_MEDIA = json.dumps([
    {
        "id": 24924,
        "date": "2026-06-02T10:13:00",
        "slug": "daft-sitrep_mve_rdc_n18_01_06_2026_jo_pa-final-1",
        "source_url": "https://insp.cd/wp-content/uploads/2026/06/Daft-SitRep_MVE_RDC_N18_01_06_2026_JO_PA-Final-1.pdf",
        "title": {"rendered": "Daft SitRep_MVE_RDC_N18_01_06_2026_JO_PA Final (1)"},
    }
]).encode("utf-8")


_INSP_WP_POSTS_TWO_EDITIONS = json.dumps([
    {
        "id": 24925,
        "date": "2026-06-03T09:04:00",
        "slug": "sitrep-mve-n-019-mvb-17-2026",
        "link": "https://insp.cd/sitrep-mve-n-019-mvb-17-2026/",
        "title": {"rendered": "SitRep MVE N° 019/MVB_17/2026"},
        "content": {"rendered": "<p>Situation du 2 juin 2026</p>"},
    },
    {
        "id": 24923,
        "date": "2026-06-02T10:12:00",
        "slug": "sitrep-mve-n-018-mvb-17-2026",
        "link": "https://insp.cd/sitrep-mve-n-018-mvb-17-2026/",
        "title": {"rendered": "SitRep MVE N° 018/MVB_17/2026"},
        "content": {"rendered": "<p>Situation du 1 juin 2026</p>"},
    },
]).encode("utf-8")

_INSP_WP_MEDIA_TWO_EDITIONS = json.dumps([
    {
        "id": 24926,
        "date": "2026-06-03T09:05:00",
        "slug": "sitrep_mve_rdc_n19_02_06_2026",
        "source_url": "https://insp.cd/wp-content/uploads/2026/06/SitRep_MVE_RDC_N19_02_06_2026.pdf",
        "title": {"rendered": "SitRep_MVE_RDC_N19_02_06_2026"},
    },
    {
        "id": 24924,
        "date": "2026-06-02T10:13:00",
        "slug": "daft-sitrep_mve_rdc_n18_01_06_2026_jo_pa-final-1",
        "source_url": "https://insp.cd/wp-content/uploads/2026/06/Daft-SitRep_MVE_RDC_N18_01_06_2026_JO_PA-Final-1.pdf",
        "title": {"rendered": "Daft SitRep_MVE_RDC_N18_01_06_2026_JO_PA Final (1)"},
    },
]).encode("utf-8")


def _insp_two_edition_fetch(url: str, **_kwargs):
    if "search=" in url:
        return b"[]", 200, "application/json"
    if "/posts?" in url:
        return _INSP_WP_POSTS_TWO_EDITIONS, 200, "application/json"
    if "/media?" in url:
        return _INSP_WP_MEDIA_TWO_EDITIONS, 200, "application/json"
    if url.endswith(".pdf"):
        return b"%PDF-1.7\nsitrep\n", 200, "application/pdf"
    raise AssertionError(f"unexpected URL {url}")


def _insp_wordpress_source():
    return {
        "registry_id": "insp-wordpress-sitrep-feed",
        "title": "INSP WordPress SitRep feed",
        "publisher": "INSP / INRB",
        "source_tier": "national_moh",
        "feeds": ["counts", "geography", "laboratory"],
        "landing_url": "https://insp.cd",
        "api_request": {
            "type": "wordpress_rest",
            "response_kind": "insp_wordpress_sitrep_feed",
            "url": "https://insp.cd/wp-json/wp/v2",
            "posts_path": "/posts",
            "media_path": "/media",
            "search": "SitRep MVE RDC Ebola Bundibugyo",
        },
        "archive_target": "outbreak_manifest",
        "manifest_source_prefix": "inrb-sitrep",
        "latest_known": {"data_as_of": "2026-06-01"},
    }


def _insp_fetch(url: str, **_kwargs):
    if "search=" in url:
        return b"[]", 200, "application/json"
    if "/posts?" in url:
        return _INSP_WP_POSTS, 200, "application/json"
    if "/media?" in url:
        return _INSP_WP_MEDIA, 200, "application/json"
    if url.endswith(".pdf"):
        return b"%PDF-1.7\nsitrep18\n", 200, "application/pdf"
    raise AssertionError(f"unexpected URL {url}")


class TestFreshnessExtraction(unittest.TestCase):

    def test_extract_dates_handles_publisher_formats(self):
        text = (
            "Updated 2026-05-21. Data as of May 20, 2026 and 18 May 2026. "
            "SitRep N°27/MVB_10/06/2026."
        )
        self.assertEqual(
            source_ingest.extract_dates(text),
            ["2026-05-18", "2026-05-20", "2026-05-21", "2026-06-10"],
        )

    def test_extract_count_tuple_handles_cdc_shape(self):
        text = "A total of 575 suspected cases, 51 confirmed cases, and 148 suspected deaths."
        self.assertEqual(
            source_ingest.extract_count_tuple(text),
            {
                "cases_suspected": 575,
                "cases_confirmed": 51,
                "deaths_suspected": 148,
            },
        )

    def test_extract_count_tuple_does_not_read_year_as_confirmed_count(self):
        text = "First reported 15 May 2026 Confirmed cases 51 Suspected cases 653 Deaths 144"
        self.assertEqual(
            source_ingest.extract_count_tuple(text),
            {
                "cases_confirmed": 51,
                "cases_suspected": 653,
                "deaths": 144,
            },
        )

    def test_extract_count_tuple_handles_cdc_country_split(self):
        text = (
            "As of May 23, the DRC and Uganda Ministries of Health report the following: "
            "DRC: A total of 746 suspected cases, 83 confirmed cases, 176 suspected deaths, "
            "and 9 confirmed deaths. Uganda: A total of 5 confirmed cases and 1 confirmed death."
        )
        self.assertEqual(
            source_ingest.extract_count_tuple(text),
            {
                "cases_suspected": 746,
                "cases_confirmed": 88,
                "cases_confirmed_total": 88,
                "cases_confirmed_drc": 83,
                "cases_confirmed_uganda": 5,
                "deaths_suspected": 176,
                "deaths_suspected_drc": 176,
                "deaths_confirmed_drc": 9,
                "deaths_uganda": 1,
            },
        )

    def test_sitrep_number_parser_handles_underscore_delimited_filenames(self):
        self.assertEqual(
            source_ingest._sitrep_number_from_text(
                "Draft_1_SitRep_MVE_RDC_N°27_10_06_2026 (2)"
            ),
            27,
        )

    def test_fetch_url_retries_transient_http_500(self):
        class FakeResponse:
            status = 200
            headers = {"Content-Type": "application/json"}

            def read(self):
                return b"{}"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        calls = []

        def flaky_urlopen(request, **_kwargs):
            calls.append(request.full_url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(
                    request.full_url,
                    500,
                    "Internal Server Error",
                    {},
                    None,
                )
            return FakeResponse()

        with unittest.mock.patch.object(
            source_ingest.urllib.request,
            "urlopen",
            side_effect=flaky_urlopen,
        ), unittest.mock.patch.object(source_ingest.time, "sleep"):
            raw, status, content_type = source_ingest._fetch_url("https://example.test")

        self.assertEqual(b"{}", raw)
        self.assertEqual(200, status)
        self.assertEqual("application/json", content_type)
        self.assertEqual(2, len(calls))

    def test_fetch_url_percent_encodes_non_ascii_paths(self):
        class FakeResponse:
            status = 200
            headers = {"Content-Type": "application/pdf"}

            def read(self):
                return b"%PDF"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        seen_urls = []

        def capture_urlopen(request, **_kwargs):
            seen_urls.append(request.full_url)
            return FakeResponse()

        with unittest.mock.patch.object(
            source_ingest.urllib.request,
            "urlopen",
            side_effect=capture_urlopen,
        ):
            source_ingest._fetch_url("https://example.test/Draft_N°27_10_06_2026.pdf")

        self.assertEqual(
            "https://example.test/Draft_N%C2%B027_10_06_2026.pdf",
            seen_urls[0],
        )


class TestLiveSourceCheck(unittest.TestCase):

    def test_flags_newer_live_counts_against_archive(self):
        source = {
            "registry_id": "cdc-situation-summary",
            "title": "CDC",
            "publisher": "CDC",
            "source_tier": "official_cdc",
            "landing_url": "https://example.test/cdc",
            "archive_target": "outbreak_manifest",
            "manifest_source_prefix": "cdc-current-situation",
            "latest_known": {"data_as_of": "2026-05-20"},
        }
        manifest = {
            "entries": [
                {
                    "source_id": "cdc-current-situation-2026-05-20",
                    "published_at": "2026-05-20T00:00:00Z",
                    "content_hash": "0" * 64,
                    "normalized_content": {
                        "cases_suspected": 536,
                        "cases_confirmed": 34,
                        "deaths_suspected": 134,
                    },
                }
            ]
        }

        row = source_ingest.live_source_check(
            source,
            manifest,
            "2026-05-21",
            fetch_fn=lambda url: (_CDC_MAY_21, 200, "text/html"),
        )

        self.assertEqual(row["status"], "fetched")
        self.assertEqual(row["latest_detected_date"], "2026-05-21")
        self.assertEqual(row["extracted_counts"]["cases_confirmed"], 51)
        self.assertTrue(row["needs_review"])
        self.assertIn("detected_date_newer_than_archive", row["review_reasons"])
        self.assertIn("count_tuple_differs_from_latest_archive", row["review_reasons"])

    def test_context_only_date_drift_is_not_a_count_review_reason(self):
        source = {
            "registry_id": "cdc-returning-travelers",
            "title": "CDC returning travelers",
            "publisher": "CDC",
            "source_tier": "official_cdc",
            "feeds": ["travel_monitoring", "public_guidance"],
            "landing_url": "https://example.test/travel-to-us",
            "archive_target": "outbreak_manifest",
            "manifest_source_prefix": "cdc-returning-travelers-info",
            "latest_known": {"data_as_of": "2026-05-22"},
        }
        manifest = {
            "entries": [
                {
                    "source_id": "cdc-returning-travelers-info-2026-05-22-live",
                    "published_at": "2026-05-22T00:00:00Z",
                    "content_hash": "0" * 64,
                    "normalized_content": {},
                }
            ]
        }

        row = source_ingest.live_source_check(
            source,
            manifest,
            "2026-05-25",
            fetch_fn=lambda url: (_CDC_CONTEXT_MAY_26, 200, "text/html"),
        )

        self.assertEqual(row["latest_detected_date"], "2026-05-26")
        self.assertEqual(row["feeds"], ["travel_monitoring", "public_guidance"])
        self.assertFalse(row["extracted_counts"])
        self.assertTrue(row["needs_review"])
        self.assertIn("context_update_date_newer_than_archive", row["review_reasons"])
        self.assertNotIn("detected_date_newer_than_archive", row["review_reasons"])

    def test_air_preferred_fetch_failure_requests_air_capture(self):
        source = {
            "registry_id": "ifrc-appeals-press",
            "title": "IFRC",
            "publisher": "IFRC",
            "source_tier": "humanitarian",
            "feeds": ["response_capacity", "border_readiness"],
            "landing_url": "https://example.test/ifrc",
            "archive_target": "outbreak_manifest",
            "manifest_source_prefix": "ifrc-regional-risk-response",
            "extractor_backend": "air_preferred",
            "latest_known": {"data_as_of": "2026-05-21"},
        }

        def blocked(_url: str):
            raise urllib.error.HTTPError(_url, 403, "Forbidden", {}, None)

        row = source_ingest.live_source_check(source, {"entries": []}, "2026-05-25", fetch_fn=blocked)

        self.assertEqual("air_capture_required", row["status"])
        self.assertTrue(row["needs_review"])
        self.assertEqual(["air_capture_required"], row["review_reasons"])
        self.assertEqual("air_preferred", row["capture_backend"])

    def test_hdx_package_check_records_resource_metadata(self):
        source = {
            "registry_id": "flowminder-drc-health-zone-popmob",
            "title": "Flowminder",
            "publisher": "Flowminder",
            "source_tier": "open_covariate",
            "landing_url": "https://data.humdata.org/dataset/example",
            "hdx_package_id": "bd5781f3-9c6a-427a-955b-ce2b59def8c3",
            "archive_target": "external_covariate_metadata",
            "manifest_source_prefix": None,
            "latest_known": {"data_as_of": "2026-03-31"},
        }

        row = source_ingest.live_source_check(
            source,
            {"entries": []},
            "2026-05-23",
            fetch_fn=lambda url: (_HDX_PACKAGE, 200, "application/json"),
        )

        self.assertEqual(row["status"], "fetched")
        self.assertEqual(row["latest_detected_date"], "2026-05-22")
        self.assertEqual(row["hdx_package"]["license_id"], "cc-by")
        self.assertEqual(
            row["hdx_package"]["resources"][0]["resource_id"],
            "a29c006b-e958-4f2f-be13-bd4f12ef9318",
        )
        self.assertFalse(row["extracted_counts"])

    def test_drc_moh_dashboard_check_extracts_reports_and_pdf_assets(self):
        source = {
            "registry_id": "drc-moh-epidemie-dashboard",
            "title": "DRC MoH dashboard",
            "publisher": "DRC Ministry of Health",
            "source_tier": "national_moh",
            "landing_url": "https://sante.gouv.cd/epidemie/ebola-bundibugyo-2026",
            "api_request": {
                "type": "graphql",
                "response_kind": "drc_moh_epidemie_dashboard",
                "url": "https://administration.sante.gouv.cd/graphql",
                "query": "query { epidemie(id: \"ebola-bundibugyo-2026\", idType: SLUG) { name } }",
            },
            "archive_target": "outbreak_manifest",
            "manifest_source_prefix": "drc-moh-epidemie-dashboard",
            "latest_known": {"data_as_of": "2026-05-22"},
        }

        row = source_ingest.live_source_check(
            source,
            {"entries": []},
            "2026-05-23",
            fetch_fn=lambda url, **kwargs: (_DRC_MOH_GRAPHQL, 200, "application/json"),
        )

        self.assertEqual(row["status"], "fetched")
        self.assertEqual(row["api_url"], "https://administration.sante.gouv.cd/graphql")
        self.assertEqual(row["latest_detected_date"], "2026-05-23")
        self.assertEqual(row["drc_moh_dashboard"]["report_count"], 2)
        self.assertEqual(
            row["drc_moh_dashboard"]["latest_report"]["reported_rows"][0]["province"],
            "Sud-Kivu",
        )
        self.assertEqual(row["extracted_counts"]["dashboard_zone_rows_confirmed_total"], 1)
        self.assertEqual(row["extracted_counts"]["dashboard_all_bulletins_reported_cases_total"], 167)
        self.assertEqual(row["extracted_counts"]["dashboard_all_bulletins_confirmed_total"], 16)
        self.assertEqual(row["extracted_counts"]["dashboard_all_bulletins_deaths_total"], 35)
        self.assertEqual(
            row["drc_moh_dashboard"]["dashboard_aggregate"]["scope"],
            "all_published_bulletins",
        )
        self.assertTrue(row["needs_review"])
        self.assertIn("drc_moh_table_semantics_source_review", row["review_reasons"])
        self.assertIn("latest_report_pdf_missing", row["review_reasons"])
        self.assertIn("bytes_not_in_manifest", row["review_reasons"])
        self.assertEqual(
            row["drc_moh_dashboard"]["official_pdf_assets"][0]["url"],
            "https://administration.sante.gouv.cd/wp-content/uploads/2026/05/SitRep_MVE_RDC_20260512-FDv2_IM.pdf",
        )

    def test_github_release_check_uses_release_asset_digest_as_content_hash(self):
        source = {
            "registry_id": "inrb-umie-ebola-drc-2026-github",
            "title": "INRB GitHub releases",
            "publisher": "INRB / INSP / UMIE",
            "source_tier": "national_moh",
            "landing_url": "https://github.com/INRB-UMIE/Ebola_DRC_2026/releases",
            "github_release": {
                "repo": "INRB-UMIE/Ebola_DRC_2026",
                "api_url": "https://api.github.com/repos/INRB-UMIE/Ebola_DRC_2026/releases/latest",
                "asset_name_regex": "build-.*\\.tar\\.gz",
            },
            "archive_target": "outbreak_manifest",
            "manifest_source_prefix": "inrb-umie-ebola-drc-2026",
            "latest_known": {"data_as_of": "2026-05-26"},
        }

        row = source_ingest.live_source_check(
            source,
            {"entries": []},
            "2026-05-27",
            fetch_fn=lambda url, **kwargs: (_INRB_GITHUB_RELEASE, 200, "application/json"),
        )

        self.assertEqual(row["status"], "fetched")
        self.assertEqual(row["latest_detected_date"], "2026-05-27")
        self.assertEqual(
            row["content_hash"],
            "6d13fed81a6305c1d7ac12d53c86da40718d37470352c885b9f79a097ed7aaf9",
        )
        self.assertEqual(row["github_release"]["tag_name"], "build-2026-05-27-059661a")
        self.assertTrue(row["needs_review"])
        self.assertIn("bytes_not_in_manifest", row["review_reasons"])

    def test_insp_wordpress_check_pairs_latest_sitrep_post_and_pdf(self):
        row = source_ingest.live_source_check(
            _insp_wordpress_source(),
            {"entries": []},
            "2026-06-03",
            fetch_fn=_insp_fetch,
        )

        self.assertEqual(row["status"], "fetched")
        self.assertEqual(row["latest_detected_date"], "2026-06-02")
        self.assertEqual(18, row["insp_wordpress"]["sitrep_number"])
        self.assertEqual(24924, row["insp_wordpress"]["pdf_asset"]["id"])
        self.assertTrue(row["needs_review"])
        self.assertIn("insp_wordpress_source_review_required", row["review_reasons"])

    def test_insp_wordpress_bot_protection_failure_is_explicit(self):
        blocked = json.dumps({
            "message": (
                "Access denied by Imunify360 bot-protection. "
                "IPs used for automation should be whitelisted"
            )
        }).encode("utf-8")

        row = source_ingest.live_source_check(
            _insp_wordpress_source(),
            {"entries": []},
            "2026-06-03",
            fetch_fn=lambda _url, **_kwargs: (blocked, 200, "application/json"),
        )

        self.assertEqual("fetch_failed", row["status"])
        self.assertIn("bot protection", row["error"])
        self.assertIn("whitelisted", row["error"])

    def test_insp_wordpress_non_array_replies_name_the_response(self):
        payload = source_ingest._wp_array_payload
        self.assertEqual([{"id": 1}], payload([{"id": 1}], "posts"))
        for label in ("posts", "media", "posts fallback", "media fallback"):
            with self.subTest(label=label), self.assertRaises(ValueError) as caught:
                payload({"code": "rest_no_route", "message": "No route was found"}, label)
            self.assertEqual(
                f"INSP WordPress {label} response must be an array, got object: No route was found",
                str(caught.exception),
            )
        for message in ("Blocked by bot protection", "Access Denied", "Imunify360 bot-protection"):
            with self.subTest(message=message), self.assertRaises(ValueError) as caught:
                payload({"message": message}, "posts")
            self.assertEqual(f"INSP WordPress posts blocked by upstream bot protection: {message}", str(caught.exception))
        for reply, kind in (("text", "str"), (None, "NoneType"), (7, "int")):
            with self.subTest(reply=reply), self.assertRaises(ValueError) as caught:
                payload(reply, "media")
            self.assertEqual(f"INSP WordPress media response must be an array, got {kind}", str(caught.exception))

    def test_insp_wordpress_upstream_text_prints_as_one_safe_line(self):
        # A newline could forge a second ERROR line, an escape code could drive the
        # terminal, and an unpaired surrogate would crash the error handler's print.
        hostile = "Access denied\nERROR: forged \x1b[31m \ud800 " + "x" * 500
        with self.assertRaises(ValueError) as caught:
            source_ingest._wp_array_payload({"message": hostile}, "posts")
        error = str(caught.exception)
        self.assertTrue(error.startswith("INSP WordPress posts blocked by upstream bot protection: Access denied\\n"))
        self.assertNotIn("\n", error)
        self.assertNotIn("\x1b", error)
        self.assertIn("\\ud800", error)
        error.encode("utf-8")
        self.assertLess(len(error), 400)
        self.assertEqual("Acc\u00e8s refus\u00e9", source_ingest._upstream_text("Acc\u00e8s refus\u00e9"))

    def test_insp_wordpress_pull_stages_api_pdf_and_sidecars(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original = source_ingest.DROPBOX
            original_floor = source_ingest._reviewed_sitrep_floor
            try:
                source_ingest.DROPBOX = pathlib.Path(tmpdir)
                source_ingest._reviewed_sitrep_floor = lambda: 17
                code = source_ingest.pull_insp_wordpress_source(
                    _insp_wordpress_source(),
                    "2026-06-03",
                    fetch_fn=_insp_fetch,
                    now_fn=lambda: "2026-06-03T00:00:00Z",
                )
                files = sorted(path.name for path in source_ingest.DROPBOX.iterdir())
                meta = json.loads(
                    (
                        source_ingest.DROPBOX
                        / "insp-wordpress-sitrep-n018-pdf-media24924-2026-06-02.pdf.meta.json"
                    ).read_text(encoding="utf-8")
                )
            finally:
                source_ingest.DROPBOX = original
                source_ingest._reviewed_sitrep_floor = original_floor

        self.assertEqual(0, code)
        self.assertIn("insp-wordpress-sitrep-n018-api-wp24923-2026-06-02.json", files)
        self.assertIn("insp-wordpress-sitrep-n018-pdf-media24924-2026-06-02.pdf", files)
        self.assertEqual("source_review", meta["extraction_status"])
        self.assertEqual(18, meta["normalized_content"]["sitrep_number"])
        self.assertIn("reviewed_sitrep_promotion_json", meta["normalized_content"]["model_use"])

    def _pdf_requests(self, floor, *, prestage=False):
        requested = []

        def fetch(url, **kwargs):
            requested.append(url)
            return _insp_fetch(url, **kwargs)

        with tempfile.TemporaryDirectory() as tmpdir:
            original = source_ingest.DROPBOX
            original_floor = source_ingest._reviewed_sitrep_floor
            try:
                source_ingest.DROPBOX = pathlib.Path(tmpdir)
                source_ingest._reviewed_sitrep_floor = lambda: floor
                if prestage:
                    (source_ingest.DROPBOX / "insp-wordpress-sitrep-n018-pdf-media24924-2026-06-02.pdf.meta.json").write_text("{}", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = source_ingest.pull_insp_wordpress_source(
                        _insp_wordpress_source(),
                        "2026-06-03",
                        fetch_fn=fetch,
                        now_fn=lambda: "2026-06-03T00:00:00Z",
                    )
            finally:
                source_ingest.DROPBOX = original
                source_ingest._reviewed_sitrep_floor = original_floor
        return code, [u for u in requested if u.endswith(".pdf")], out.getvalue()

    def test_a_reviewed_edition_that_changes_or_returns_is_named(self):
        receipt = {"post_id": 10, "byte_length": 5}
        reviewed = {18: {"data_as_of": "2026-06-01"}, 219: {"data_as_of": "2026-12-19", "source_receipt": receipt}}
        post, item = {"id": 10, "date": "2026-12-21T13:14:10"}, {"id": 11, "source_url": "https://insp.cd/a.pdf", "media_details": {"filesize": 5}}
        notices = lambda *edition: source_ingest._reviewed_edition_notices([edition], reviewed)
        self.assertEqual([], notices(219, post, item))
        self.assertEqual([], notices(220, {**post, "id": 12}, item))
        self.assertEqual([], notices(18, {"id": 1, "date": "2026-06-02T08:00:00"}, item))
        self.assertEqual([], notices(219, {**post, "id": 99}, {**item, "id": 98}))  # the same file, reposted
        self.assertIn("6 bytes; the edition we reviewed had 5", notices(219, post, {**item, "media_details": {"filesize": 6}})[0])
        restarted = {"id": 99, "date": "2027-01-02T08:00:00"}
        self.assertIn("numbering restarted", notices(18, restarted, item)[0])
        self.assertIn("numbering restarted", notices(1, restarted, item)[0])

    def test_insp_wordpress_pull_requests_no_pdf_when_nothing_is_above_the_floor(self):
        code, pdfs, out = self._pdf_requests(18)
        self.assertEqual(0, code)
        self.assertEqual([], pdfs)
        self.assertIn("no PDF requested", out)

    def test_insp_wordpress_pull_does_not_refetch_an_edition_already_staged(self):
        code, pdfs, out = self._pdf_requests(17, prestage=True)
        self.assertEqual(0, code)
        self.assertEqual([], pdfs)
        self.assertIn("already staged, not requested again: N018", out)

    def test_insp_wordpress_pull_stages_every_unreviewed_edition_not_just_the_head(self):
        # SitRep 84 was lost exactly this way: its post and PDF sat in the same
        # feed payload we walked, and reading only the head dropped it silently.
        with tempfile.TemporaryDirectory() as tmpdir:
            original = source_ingest.DROPBOX
            original_floor = source_ingest._reviewed_sitrep_floor
            try:
                source_ingest.DROPBOX = pathlib.Path(tmpdir)
                source_ingest._reviewed_sitrep_floor = lambda: 17
                code = source_ingest.pull_insp_wordpress_source(
                    _insp_wordpress_source(),
                    "2026-06-04",
                    fetch_fn=_insp_two_edition_fetch,
                    now_fn=lambda: "2026-06-04T00:00:00Z",
                )
                files = sorted(path.name for path in source_ingest.DROPBOX.iterdir())
                meta = json.loads(
                    (
                        source_ingest.DROPBOX
                        / "insp-wordpress-sitrep-n018-pdf-media24924-2026-06-02.pdf.meta.json"
                    ).read_text(encoding="utf-8")
                )
            finally:
                source_ingest.DROPBOX = original
                source_ingest._reviewed_sitrep_floor = original_floor

        self.assertEqual(0, code)
        self.assertIn("insp-wordpress-sitrep-n018-pdf-media24924-2026-06-02.pdf", files)
        self.assertIn("insp-wordpress-sitrep-n019-pdf-media24926-2026-06-03.pdf", files)
        # Every sidecar carries the whole feed window, so a later reader can see
        # which editions existed at capture time without re-fetching the feed.
        self.assertEqual([18, 19], meta["normalized_content"]["feed_editions_available"])

    def test_insp_wordpress_pull_fails_when_an_advertised_edition_will_not_serve(self):
        def _fetch(url: str, **kwargs):
            if url.endswith("N19_02_06_2026.pdf"):
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            return _insp_two_edition_fetch(url, **kwargs)

        with tempfile.TemporaryDirectory() as tmpdir:
            original = source_ingest.DROPBOX
            original_floor = source_ingest._reviewed_sitrep_floor
            try:
                source_ingest.DROPBOX = pathlib.Path(tmpdir)
                source_ingest._reviewed_sitrep_floor = lambda: 17
                code = source_ingest.pull_insp_wordpress_source(
                    _insp_wordpress_source(),
                    "2026-06-04",
                    fetch_fn=_fetch,
                    now_fn=lambda: "2026-06-04T00:00:00Z",
                )
                files = sorted(path.name for path in source_ingest.DROPBOX.iterdir())
            finally:
                source_ingest.DROPBOX = original
                source_ingest._reviewed_sitrep_floor = original_floor

        self.assertEqual(2, code)
        # The edition that did download is still staged; the failure is reported
        # rather than swallowed, so the gap cannot pass as a healthy capture.
        self.assertIn("insp-wordpress-sitrep-n018-pdf-media24924-2026-06-02.pdf", files)
        self.assertNotIn("insp-wordpress-sitrep-n019-pdf-media24926-2026-06-03.pdf", files)

    def test_insp_wordpress_html_challenge_on_the_api_is_named(self):
        # insp.cd's Cloudflare served this page with HTTP 200 on 2026-12-18; it used
        # to surface only as "Expecting value: line 1 column 1".
        page = b"<!DOCTYPE html><html><head><title>One moment, please...</title></head></html>"
        row = source_ingest.live_source_check(
            _insp_wordpress_source(),
            {"entries": []},
            "2026-06-03",
            fetch_fn=lambda _url, **_kwargs: (page, 200, "text/html; charset=utf-8"),
        )
        self.assertEqual("fetch_failed", row["status"])
        self.assertIn("bot challenge", row["error"])
        self.assertIn("One moment, please...", row["error"])

    def _pull_two_editions(self, pdf_reply):
        requested: list[str] = []

        def _fetch(url: str, **kwargs):
            if url.endswith(".pdf"):
                requested.append(url)
                return pdf_reply(url)
            return _insp_two_edition_fetch(url, **kwargs)

        with tempfile.TemporaryDirectory() as tmpdir:
            original = source_ingest.DROPBOX
            original_floor = source_ingest._reviewed_sitrep_floor
            try:
                source_ingest.DROPBOX = pathlib.Path(tmpdir)
                source_ingest._reviewed_sitrep_floor = lambda: 17
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = source_ingest.pull_insp_wordpress_source(
                        _insp_wordpress_source(),
                        "2026-06-04",
                        fetch_fn=_fetch,
                        now_fn=lambda: "2026-06-04T00:00:00Z",
                    )
                files = sorted(path.name for path in source_ingest.DROPBOX.iterdir())
            finally:
                source_ingest.DROPBOX = original
                source_ingest._reviewed_sitrep_floor = original_floor
        return code, files, requested, out.getvalue()

    def test_insp_wordpress_pull_never_stages_a_challenge_page_as_the_pdf(self):
        page = b"<html><head><title>One moment, please...</title></head></html>"
        code, files, requested, output = self._pull_two_editions(
            lambda _url: (page, 200, "text/html")
        )
        self.assertEqual(2, code)
        self.assertFalse([name for name in files if name.endswith(".pdf")])
        self.assertEqual(1, len(requested))
        self.assertIn("not a PDF", output)
        self.assertIn("BLOCKED", output)
        self.assertIn("N019 (not requested:", output)

    def test_insp_wordpress_pull_stops_on_a_challenge_status(self):
        def _refuse(url):
            raise urllib.error.HTTPError(url, 415, "Unsupported Media Type", {}, None)

        code, files, requested, output = self._pull_two_editions(_refuse)
        self.assertEqual(2, code)
        self.assertEqual([], files)
        self.assertEqual(1, len(requested))
        self.assertIn("HTTP 415", output)
        self.assertIn("BLOCKED", output)

    def test_not_a_pdf_accepts_real_pdf_bytes(self):
        self.assertIsNone(source_ingest._not_a_pdf(b"%PDF-1.7\n", "application/pdf"))
        self.assertIsNone(source_ingest._upstream_challenge(b'[{"id": 1}]', "text/html"))
        self.assertIn("content_type=application/octet-stream",
                      source_ingest._not_a_pdf(b"\x00\x01", "application/octet-stream"))


class TestDropboxScan(unittest.TestCase):

    def test_scan_dropbox_uses_sidecar_registry_id_for_json_and_pdf_payloads(self):
        registry = {
            "sources": [
                {
                    "registry_id": "afro-weekly-sitrep",
                    "filename_hints": ["SitRep"],
                    "archive_target": "outbreak_manifest",
                },
                {
                    "registry_id": "drc-moh-epidemie-dashboard",
                    "filename_hints": ["drc-moh-epidemie-dashboard"],
                    "archive_target": "outbreak_manifest",
                },
            ]
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            original = source_ingest.DROPBOX
            try:
                source_ingest.DROPBOX = pathlib.Path(tmpdir)
                pdf = source_ingest.DROPBOX / "drc-moh-epidemie-dashboard-SitRep.pdf"
                payload = source_ingest.DROPBOX / "drc-moh-epidemie-dashboard-sitrep-008.json"
                for path in (pdf, payload):
                    path.write_bytes(b"payload")
                    path.with_name(path.name + ".meta.json").write_text(
                        '{"registry_id":"drc-moh-epidemie-dashboard"}',
                        encoding="utf-8",
                    )
                rows = source_ingest.scan_dropbox(registry, {"entries": []})
            finally:
                source_ingest.DROPBOX = original

        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {row["registry_id"] for row in rows},
            {"drc-moh-epidemie-dashboard"},
        )


if __name__ == "__main__":
    unittest.main()
