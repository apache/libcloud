# Licensed to the Apache Software Foundation (ASF) under one or more
# contributor license agreements.  See the NOTICE file distributed with
# this work for additional information regarding copyright ownership.
# The ASF licenses this file to You under the Apache License, Version 2.0
# (the "License"); you may not use this file except in compliance with
# the License.  You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and

import sys
import unittest
from unittest.mock import Mock, patch

from libcloud.test import MockHttp
from libcloud.dns.types import ZoneDoesNotExistError, RecordDoesNotExistError
from libcloud.utils.py3 import httplib
from libcloud.test.secrets import DNS_PARAMS_GOOGLE, DNS_KEYWORD_PARAMS_GOOGLE
from libcloud.common.google import GoogleBaseAuthConnection
from libcloud.dns.drivers.google import GoogleDNSDriver
from libcloud.test.file_fixtures import DNSFileFixtures
from libcloud.test.common.test_google import GoogleTestCase, GoogleAuthMockHttp


class GoogleTests(GoogleTestCase):
    def setUp(self):
        GoogleDNSMockHttp.test = self
        GoogleDNSDriver.connectionCls.conn_class = GoogleDNSMockHttp
        GoogleBaseAuthConnection.conn_class = GoogleAuthMockHttp
        GoogleDNSMockHttp.type = None
        GoogleDNSMockHttp.history.clear()
        kwargs = DNS_KEYWORD_PARAMS_GOOGLE.copy()
        kwargs["auth_type"] = "IA"
        self.driver = GoogleDNSDriver(*DNS_PARAMS_GOOGLE, **kwargs)

    def test_default_scopes(self):
        self.assertIsNone(self.driver.scopes)

    def test_list_zones(self):
        zones = self.driver.list_zones()

        sent = GoogleDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/dns/v1/projects/project_name/managedZones")

        self.assertEqual(len(zones), 2)

    def test_list_records(self):
        zone = self.driver.list_zones()[0]
        GoogleDNSMockHttp.history.clear()

        records = self.driver.list_records(zone=zone)

        sent = GoogleDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, f"/dns/v1/projects/project_name/managedZones/{zone.id}/rrsets")

        self.assertEqual(len(records), 3)

    def test_list_zones_follows_token_on_empty_page(self) -> None:
        empty_page = Mock(object={"nextPageToken": "next"})
        last_page = Mock(object={"managedZones": [{"name": "example", "dnsName": "example.com."}]})
        with patch.object(
            self.driver.connection, "request", side_effect=[empty_page, last_page]
        ) as request:
            zones = self.driver.list_zones()

        self.assertEqual([zone.id for zone in zones], ["example"])
        self.assertEqual(request.call_args.kwargs["params"], {"pageToken": "next"})

    def test_empty_record_response_without_rrsets(self) -> None:
        zone = self.driver.get_zone("example-com")
        with patch.object(self.driver.connection, "request") as request:
            request.return_value.object = {"kind": "dns#resourceRecordSetsListResponse"}
            self.assertEqual(self.driver.list_records(zone), [])

    def test_get_missing_record_without_rrsets(self) -> None:
        zone = self.driver.get_zone("example-com")
        with (
            patch.object(self.driver, "get_zone", return_value=zone),
            patch.object(self.driver.connection, "request") as request,
        ):
            request.return_value.object = {"kind": "dns#resourceRecordSetsListResponse"}
            with self.assertRaises(RecordDoesNotExistError):
                self.driver.get_record(zone.id, "A:missing")

    def test_get_zone(self):
        zone = self.driver.get_zone("example-com")

        sent = GoogleDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/dns/v1/projects/project_name/managedZones/example-com")

        self.assertEqual(zone.id, "example-com")
        self.assertEqual(zone.domain, "example.com")

    def test_get_zone_does_not_exist(self):
        GoogleDNSMockHttp.type = "ZONE_DOES_NOT_EXIST"

        try:
            self.driver.get_zone("example-com")
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, "example-com")
        else:
            self.fail("Exception not thrown")

    def test_get_record(self):
        GoogleDNSMockHttp.type = "FILTER_ZONES"
        zone = self.driver.list_zones()[0]
        GoogleDNSMockHttp.history.clear()

        record = self.driver.get_record(zone.id, "A:foo")

        # [0] /dns/v1/projects/project_name/managedZones/{zone.id}
        # [1] /dns/v1/projects/project_name/managedZones/{zone.id}/rrsets
        sent = GoogleDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, f"/dns/v1/projects/project_name/managedZones/{zone.id}/rrsets")
        self.assertEqual(len(sent.query["type"]), 1)
        self.assertEqual(sent.query["type"].pop(), "A")
        self.assertEqual(len(sent.query["name"]), 1)
        self.assertEqual(sent.query["name"].pop(), "foo.example.com.")

        self.assertEqual(record.id, "A:foo")
        self.assertEqual(record.fqdn, "foo.example.com.")
        self.assertEqual(record.type, "A")
        self.assertEqual(record.zone.id, "example-com")

    def test_get_record_id_round_trips_relative_name_matching_zone(self):
        GoogleDNSMockHttp.type = "FILTER_ZONES"
        zone = self.driver.get_zone("example-com")
        record_id = "A:example.com.example.com."
        self.driver.get_record(zone.id, record_id)
        sent = GoogleDNSMockHttp.history.pop()
        self.assertEqual(sent.query["name"].pop(), "example.com.example.com.")

    def test_get_record_in_root_zone_uses_single_root_dot(self):
        from libcloud.dns.base import Zone
        from libcloud.dns.types import RecordDoesNotExistError

        root_zone = Zone(id=".", domain=".", type="master", ttl=1, driver=self.driver)
        captured = {}

        class Response:
            object = {"rrsets": []}

        def request(action, method=None, params=None):
            captured["params"] = params
            return Response()

        with (
            patch.object(self.driver, "get_zone", return_value=root_zone),
            patch.object(self.driver.connection, "request", side_effect=request),
        ):
            with self.assertRaises(RecordDoesNotExistError):
                self.driver.get_record(".", "A:internal")

        self.assertEqual(captured["params"]["name"], "internal.")

    def test_get_record_zone_does_not_exist(self):
        GoogleDNSMockHttp.type = "ZONE_DOES_NOT_EXIST"

        try:
            self.driver.get_record("example-com", "A:a")
        except ZoneDoesNotExistError as e:
            self.assertEqual(e.zone_id, "example-com")
        else:
            self.fail("Exception not thrown")

    def test_get_record_record_does_not_exist(self):
        GoogleDNSMockHttp.type = "RECORD_DOES_NOT_EXIST"
        try:
            self.driver.get_record("example-com", "A:foo")
        except RecordDoesNotExistError as e:
            self.assertEqual(e.record_id, "A:foo")
        else:
            self.fail("Exception not thrown")

    def test_create_zone(self):
        extra = {"description": "new domain for example.org"}
        zone = self.driver.create_zone("example.org", extra)

        sent = GoogleDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/dns/v1/projects/project_name/managedZones")
        self.assertEqual(sent.json["name"], "example-org")
        self.assertEqual(sent.json["dnsName"], "example.org.")

        self.assertEqual(zone.domain, "example.org")
        self.assertEqual(zone.extra["description"], extra["description"])
        self.assertEqual(len(zone.extra["nameServers"]), 4)

    def test_delete_zone(self):
        zone = self.driver.get_zone("example-com")
        res = self.driver.delete_zone(zone)

        sent = GoogleDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, "/dns/v1/projects/project_name/managedZones/example-com")

        self.assertTrue(res)

    def test_ex_bulk_record_changes(self):
        zone = self.driver.get_zone("example-com")
        records = self.driver.ex_bulk_record_changes(zone, {})

        self.assertEqual(records["additions"][0].fqdn, "foo.example.com.")
        self.assertEqual(records["additions"][0].type, "A")

        self.assertEqual(records["deletions"][0].fqdn, "bar.example.com.")
        self.assertEqual(records["deletions"][0].type, "A")


class GoogleDNSMockHttp(MockHttp):
    fixtures = DNSFileFixtures("google")
    keep_history = True

    def _dns_v1_projects_project_name_managedZones(self, method, url, body, headers):
        if method == "POST":
            body = self.fixtures.load("zone_create.json")
        else:
            body = self.fixtures.load("zone_list.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _dns_v1_projects_project_name_managedZones_FILTER_ZONES(self, method, url, body, headers):
        body = self.fixtures.load("zone_list.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _dns_v1_projects_project_name_managedZones_example_com_rrsets_FILTER_ZONES(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("record.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _dns_v1_projects_project_name_managedZones_example_com_rrsets(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("records_list.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _dns_v1_projects_project_name_managedZones_example_com(self, method, url, body, headers):
        if method == "GET":
            body = self.fixtures.load("managed_zones_1.json")
        elif method == "DELETE":
            body = None
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _dns_v1_projects_project_name_managedZones_example_com_changes(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("record_changes.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _dns_v1_projects_project_name_managedZones_example_com_ZONE_DOES_NOT_EXIST(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("get_zone_does_not_exists.json")
        return (httplib.NOT_FOUND, body, {}, httplib.responses[httplib.NOT_FOUND])

    def _dns_v1_projects_project_name_managedZones_example_com_RECORD_DOES_NOT_EXIST(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("managed_zones_1.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _dns_v1_projects_project_name_managedZones_example_com_rrsets_RECORD_DOES_NOT_EXIST(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("no_record.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _dns_v1_projects_project_name_managedZones_example_com_rrsets_ZONE_DOES_NOT_EXIST(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("get_zone_does_not_exists.json")
        return (httplib.NOT_FOUND, body, {}, httplib.responses[httplib.NOT_FOUND])

    def _dns_v1_projects_project_name_managedZones_example_com_FILTER_ZONES(
        self, method, url, body, headers
    ):
        body = self.fixtures.load("zone.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])


if __name__ == "__main__":
    sys.exit(unittest.main())
