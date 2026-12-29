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
# limitations under the License.

import sys
import json
import unittest
from unittest.mock import patch

from libcloud.test import MockHttp
from libcloud.dns.base import Zone, RecordType
from libcloud.utils.py3 import httplib
from libcloud.test.secrets import DNS_PARAMS_GODADDY
from libcloud.test.file_fixtures import DNSFileFixtures
from libcloud.dns.drivers.godaddy import GoDaddyDNSDriver


class GoDaddyTests(unittest.TestCase):
    def setUp(self):
        GoDaddyMockHttp.type = None
        GoDaddyMockHttp.history.clear()
        GoDaddyDNSDriver.connectionCls.conn_class = GoDaddyMockHttp
        self.driver = GoDaddyDNSDriver(*DNS_PARAMS_GODADDY)

    def assertHasKeys(self, dictionary, keys):
        for key in keys:
            self.assertTrue(key in dictionary, 'key "%s" not in dictionary' % (key))

    def test_format_apex_record_uses_provider_marker(self):
        payload = self.driver._format_record(None, RecordType.A, "192.0.2.1", None)
        self.assertEqual(payload["name"], "@")

    def test_record_type_map_maps_ns_to_ns(self):
        self.assertEqual(self.driver.RECORD_TYPE_MAP[RecordType.NS], "NS")
        for record_type, provider_type in self.driver.RECORD_TYPE_MAP.items():
            self.assertEqual(provider_type, record_type)

    def test_create_ns_record(self):
        zone = Zone(
            id="177184419",
            domain="aperture-platform.com",
            type="master",
            ttl=None,
            driver=self.driver,
        )
        record = self.driver.create_record(
            zone=zone,
            name="",
            type=RecordType.NS,
            data="ns1.example.com",
        )

        sent = GoDaddyMockHttp.history.pop()
        self.assertEqual(sent.method, "PATCH")
        self.assertEqual(sent.url, "/v1/domains/aperture-platform.com/records")
        data = sent.json[0]
        self.assertEqual(data["type"], "NS")
        self.assertEqual(data["name"], "@")
        self.assertEqual(data["data"], "ns1.example.com")

        self.assertEqual(record.id, "@:NS")
        self.assertEqual(record.name, "")
        self.assertEqual(record.type, RecordType.NS)
        self.assertEqual(record.data, "ns1.example.com")

    def test_list_zones(self):
        zones = self.driver.list_zones()

        sent = GoDaddyMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/domains/")

        self.assertEqual(len(zones), 5)
        self.assertEqual(zones[0].id, "177184419")
        self.assertEqual(zones[0].domain, "aperture-platform.com")

    def test_ex_check_availability(self):
        check = self.driver.ex_check_availability("wazzlewobbleflooble.com")
        self.assertEqual(check.available, True)
        self.assertEqual(check.price, 14.99)

    def test_ex_list_tlds(self):
        tlds = self.driver.ex_list_tlds()
        self.assertEqual(len(tlds), 331)
        self.assertEqual(tlds[0].name, "academy")
        self.assertEqual(tlds[0].type, "GENERIC")

    def test_ex_get_purchase_schema(self):
        schema = self.driver.ex_get_purchase_schema("com")
        self.assertEqual(schema["id"], "https://api.godaddy.com/DomainPurchase#")

    def test_ex_get_agreements(self):
        ags = self.driver.ex_get_agreements("com")
        self.assertEqual(len(ags), 1)
        self.assertEqual(ags[0].title, "Domain Name Registration Agreement")

    def test_ex_purchase_domain(self):
        fixtures = DNSFileFixtures("godaddy")
        document = fixtures.load("purchase_request.json")
        order = self.driver.ex_purchase_domain(document)
        self.assertEqual(order.order_id, 1)

    def test_list_records(self):
        zone = Zone(
            id="177184419",
            domain="aperture-platform.com",
            type="master",
            ttl=None,
            driver=self.driver,
        )
        records = self.driver.list_records(zone)

        sent = GoDaddyMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/domains/aperture-platform.com/records")

        self.assertEqual(len(records), 14)
        self.assertEqual(records[0].type, RecordType.A)
        self.assertEqual(records[0].name, "")
        self.assertEqual(records[0].data, "50.63.202.42")
        self.assertEqual(records[0].id, "@:A")

        ns_records = [r for r in records if r.type == RecordType.NS]
        self.assertEqual(len(ns_records), 2)
        self.assertEqual(ns_records[0].id, "@:NS")

    def test_get_record(self):
        record = self.driver.get_record("aperture-platform.com", "www:A")

        # [0] /v1/domains/aperture-platform.com/records/A/www
        # [1] /v1/domains/aperture-platform.com/
        sent = GoDaddyMockHttp.history[0]
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/domains/aperture-platform.com/records/A/www")

        self.assertEqual(record.id, "www:A")
        self.assertEqual(record.name, "www")
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.data, "50.63.202.42")

    def test_create_record(self):
        zone = Zone(
            id="177184419",
            domain="aperture-platform.com",
            type="master",
            ttl=None,
            driver=self.driver,
        )
        record = self.driver.create_record(
            zone=zone,
            name="www.aperture-platform.com.",
            type=RecordType.A,
            data="50.63.202.42",
        )

        sent = GoDaddyMockHttp.history.pop()
        self.assertEqual(sent.method, "PATCH")
        self.assertEqual(sent.url, "/v1/domains/aperture-platform.com/records")
        data = sent.json[0]
        self.assertEqual(data["name"], "www")
        self.assertEqual(data["type"], "A")
        self.assertEqual(data["data"], "50.63.202.42")

        self.assertEqual(record.id, "www:A")
        self.assertEqual(record.name, "www")
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.data, "50.63.202.42")

    def test_update_record(self):
        record = self.driver.get_record("aperture-platform.com", "www:A")
        record = self.driver.update_record(
            record=record,
            name="www.aperture-platform.com.",
            type=RecordType.A,
            data="50.63.202.22",
        )

        sent = GoDaddyMockHttp.history.pop()
        self.assertEqual(sent.method, "PUT")
        self.assertEqual(sent.url, "/v1/domains/aperture-platform.com/records/A/www")
        data = sent.json[0]
        self.assertEqual(data["name"], "www")
        self.assertEqual(data["type"], "A")
        self.assertEqual(data["data"], "50.63.202.22")

        self.assertEqual(record.id, "www:A")
        self.assertEqual(record.name, "www")
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.data, "50.63.202.22")

    def test_update_explicit_relative_name_keeps_owner(self):
        zone = Zone(
            id="zone",
            domain="example.com",
            type="master",
            ttl=None,
            driver=self.driver,
        )
        record = self.driver._to_record(
            {"name": "example.com", "type": "A", "data": "192.0.2.1", "ttl": 300},
            zone,
        )
        self.assertEqual(record.name, "example.com")

        with patch.object(self.driver, "list_records", return_value=[record]):
            with patch.object(self.driver.connection, "request") as request:
                self.driver.update_record(record, name=record.name, data="192.0.2.2")

        self.assertEqual(request.call_args.args[0], "/v1/domains/example.com/records/A/example.com")
        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(payload[0]["name"], "example.com")

    def test_create_and_update_preserve_relative_name_ending_in_zone(self):
        zone = Zone(id="zone", domain="example.com", type="master", ttl=0, driver=self.driver)
        with patch.object(self.driver.connection, "request") as request:
            created = self.driver.create_record(
                "example.com.example.com.", zone, RecordType.A, "192.0.2.1"
            )
        self.assertEqual(json.loads(request.call_args.kwargs["data"])[0]["name"], "example.com")
        self.assertEqual(created.name, "example.com")
        self.assertEqual(created.hostname, "example.com.example.com")

        with patch.object(self.driver, "list_records", return_value=[created]):
            with patch.object(self.driver.connection, "request"):
                updated = self.driver.update_record(created, data="192.0.2.2")
        self.assertEqual(updated.name, "example.com")
        self.assertEqual(updated.hostname, "example.com.example.com")

    def test_provider_relative_name_ending_in_zone_is_preserved(self):
        zone = Zone(id="zone", domain="example.com", type="master", ttl=300, driver=self.driver)
        record = self.driver._to_record(
            {"name": "www.example.com", "type": "A", "data": "192.0.2.1", "ttl": 300},
            zone,
        )
        self.assertEqual(record.name, "www.example.com")
        self.assertEqual(record.hostname, "www.example.com.example.com")

    def test_update_record_data_only_preserves_name_and_type(self):
        record = self.driver.get_record("aperture-platform.com", "www:A")
        self.driver.update_record(record=record, data="50.63.202.22")

        sent = GoDaddyMockHttp.history.pop()
        self.assertEqual(sent.url, "/v1/domains/aperture-platform.com/records/A/www")
        self.assertEqual(sent.json[0]["name"], "www")
        self.assertEqual(sent.json[0]["type"], "A")
        self.assertEqual(sent.json[0]["data"], "50.63.202.22")
        self.assertEqual(sent.json[0]["ttl"], 600)

    def test_update_preserves_sibling_values_in_replaced_rrset(self):
        zone = Zone(
            id="zone",
            domain="example.com",
            type="master",
            ttl=None,
            driver=self.driver,
        )
        record = self.driver._to_record(
            {"name": "www", "type": "A", "data": "192.0.2.1", "ttl": 300}, zone
        )
        sibling = self.driver._to_record(
            {"name": "www", "type": "A", "data": "192.0.2.2", "ttl": 300}, zone
        )
        with patch.object(self.driver, "list_records", return_value=[record, sibling]):
            with patch.object(self.driver.connection, "request") as request:
                self.driver.update_record(record, data="192.0.2.3")

        body = json.loads(request.call_args.kwargs["data"])
        self.assertCountEqual(
            body,
            [
                {"name": "www", "type": "A", "data": "192.0.2.2", "ttl": 300},
                {"name": "www", "type": "A", "data": "192.0.2.3", "ttl": 300},
            ],
        )

    def test_mx_update_preserves_sibling_with_same_data_and_other_priority(self):
        zone = Zone(id="zone", domain="example.com", type="master", ttl=None, driver=self.driver)
        sibling = self.driver._to_record(
            {
                "name": "mail",
                "type": "MX",
                "data": "mx.example.net",
                "priority": 20,
                "ttl": 300,
            },
            zone,
        )
        record = self.driver._to_record(
            {
                "name": "mail",
                "type": "MX",
                "data": "mx.example.net",
                "priority": 10,
                "ttl": 300,
            },
            zone,
        )
        with patch.object(self.driver, "list_records", return_value=[sibling, record]):
            with patch.object(self.driver.connection, "request") as request:
                self.driver.update_record(record, data="new.example.net")

        body = json.loads(request.call_args.kwargs["data"])
        self.assertCountEqual(
            [(item["data"], item["priority"]) for item in body],
            [("mx.example.net", 20), ("new.example.net", 10)],
        )

    def test_rename_adds_new_record_before_removing_old_value(self):
        zone = Zone(
            id="zone",
            domain="example.com",
            type="master",
            ttl=None,
            driver=self.driver,
        )
        record = self.driver._to_record(
            {"name": "www", "type": "A", "data": "192.0.2.1", "ttl": 300}, zone
        )
        sibling = self.driver._to_record(
            {"name": "www", "type": "A", "data": "192.0.2.2", "ttl": 300}, zone
        )
        with patch.object(self.driver, "list_records", return_value=[record, sibling]):
            with patch.object(self.driver.connection, "request") as request:
                self.driver.update_record(record, name="mail", data="192.0.2.3")

        self.assertEqual(request.call_args_list[0].kwargs["method"], "PATCH")
        self.assertEqual(request.call_args_list[1].kwargs["method"], "PUT")
        old_rrset = json.loads(request.call_args_list[1].kwargs["data"])
        self.assertEqual(len(old_rrset), 1)
        self.assertEqual(old_rrset[0]["data"], sibling.data)

    def test_update_apex_record_uses_provider_marker_and_roundtrips_id(self):
        zone = Zone(
            id="177184419",
            domain="aperture-platform.com",
            type="master",
            ttl=None,
            driver=self.driver,
        )
        record = self.driver._to_record(
            {"name": "@", "type": "A", "data": "50.63.202.42", "ttl": 300}, zone
        )
        self.assertEqual(record.name, "")
        self.assertEqual(record.id, "@:A")

        with patch.object(self.driver, "list_records", return_value=[record]):
            with patch.object(self.driver.connection, "request") as request:
                updated = self.driver.update_record(
                    record=record, name="", type=RecordType.A, data="50.63.202.22"
                )

        self.assertEqual(request.call_args.args[0], "/v1/domains/aperture-platform.com/records/A/@")
        self.assertEqual(updated.name, "")
        self.assertEqual(updated.id, "@:A")

    def test_get_zone(self):
        zone = self.driver.get_zone("aperture-platform.com")

        sent = GoDaddyMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v1/domains/aperture-platform.com/")

        self.assertEqual(zone.id, "177184419")
        self.assertEqual(zone.domain, "aperture-platform.com")

    def test_delete_zone(self):
        zone = Zone(
            id="177184419",
            domain="aperture-platform.com",
            type="master",
            ttl=None,
            driver=self.driver,
        )
        self.driver.delete_zone(zone)

        sent = GoDaddyMockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, "/v1/domains/aperture-platform.com")


class GoDaddyMockHttp(MockHttp):
    fixtures = DNSFileFixtures("godaddy")
    keep_history = True

    def _v1_domains(self, method, url, body, headers):
        body = self.fixtures.load("v1_domains.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v1_domains_aperture_platform_com(self, method, url, body, headers):
        body = self.fixtures.load("v1_domains_aperture_platform_com.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v1_domains_aperture_platform_com_records(self, method, url, body, headers):
        body = self.fixtures.load("v1_domains_aperture_platform_com_records.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v1_domains_available(self, method, url, body, headers):
        body = self.fixtures.load("v1_domains_available.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v1_domains_tlds(self, method, url, body, headers):
        body = self.fixtures.load("v1_domains_tlds.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v1_domains_aperture_platform_com_records_A_www(self, method, url, body, headers):
        body = self.fixtures.load("v1_domains_aperture_platform_com_records_A_www.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v1_domains_purchase_schema_com(self, method, url, body, headers):
        body = self.fixtures.load("v1_domains_purchase_schema_com.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v1_domains_agreements(self, method, url, body, headers):
        body = self.fixtures.load("v1_domains_agreements.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v1_domains_purchase(self, method, url, body, headers):
        body = self.fixtures.load("v1_domains_purchase.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])


if __name__ == "__main__":
    sys.exit(unittest.main())
