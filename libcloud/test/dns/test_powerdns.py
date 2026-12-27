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
import json
import unittest
from unittest.mock import Mock, patch

from libcloud.test import MockHttp, LibcloudTestCase
from libcloud.dns.base import Zone, Record
from libcloud.dns.types import RecordType, ZoneDoesNotExistError, ZoneAlreadyExistsError
from libcloud.utils.py3 import httplib
from libcloud.test.file_fixtures import DNSFileFixtures
from libcloud.dns.drivers.powerdns import PowerDNSDriver


class PowerDNSTestCase(LibcloudTestCase):
    def setUp(self):
        PowerDNSDriver.connectionCls.conn_class = PowerDNSMockHttp
        PowerDNSMockHttp.type = None
        PowerDNSMockHttp.history.clear()
        self.driver = PowerDNSDriver("testsecret")

        self.test_zone = Zone(
            id="example.com.",
            domain="example.com",
            driver=self.driver,
            type="master",
            ttl=None,
            extra={},
        )
        self.test_record = Record(
            id=None,
            name="example.com",
            data="192.0.2.1",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            extra={},
        )

    def test_create_record(self):
        record = self.test_zone.create_record(
            name="newrecord.example.com",
            type=RecordType.A,
            data="192.0.5.4",
            extra={"ttl": 86400},
        )

        sent = PowerDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "PATCH")
        self.assertEqual(sent.url, "/servers/localhost/zones/example.com.")
        rrset = sent.json["rrsets"]
        self.assertEqual(len(rrset), 1)
        self.assertEqual(rrset[0]["name"], "newrecord.example.com")
        self.assertEqual(rrset[0]["type"], "A")
        self.assertEqual(rrset[0]["records"][0]["content"], "192.0.5.4")
        self.assertEqual(rrset[0]["changetype"], "REPLACE")

        self.assertIsNone(record.id)
        self.assertEqual(record.hostname, "newrecord.example.com")
        self.assertEqual(record.data, "192.0.5.4")
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.ttl, 86400)

    def test_root_zone_record_keeps_single_root_dot(self):
        zone = self.driver._to_zone(
            {
                "id": ".",
                "name": ".",
                "kind": "Native",
                "dnssec": False,
                "account": "",
                "masters": [],
                "serial": 1,
                "notified_serial": 1,
                "last_check": 0,
            }
        )
        record = self.driver._to_record(
            {"name": "internal.", "type": "A", "content": "192.0.2.1", "ttl": 300}, zone
        )
        self.assertEqual(zone.domain, ".")
        self.assertEqual(record.name, "internal")
        self.assertEqual(record.hostname, "internal")
        self.assertEqual(record.fqdn, "internal.")

    def test_create_zone(self):
        extra = {"nameservers": ["ns1.example.org", "ns2.example.org"]}
        zone = self.driver.create_zone("example.org", extra=extra)

        sent = PowerDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/servers/localhost/zones")
        self.assertEqual(sent.json["name"], "example.org")

        self.assertEqual(zone.id, "example.org.")
        self.assertEqual(zone.domain, "example.org")
        self.assertIsNone(zone.type)
        self.assertIsNone(zone.ttl)

    def test_delete_record(self):
        self.assertTrue(self.test_record.delete())

    def test_delete_zone(self):
        self.assertTrue(self.test_zone.delete())

        sent = PowerDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, "/servers/localhost/zones/example.com.")

    def test_get_record(self):
        with self.assertRaises(NotImplementedError):
            self.driver.get_record("example.com.", "12345")

    def test_get_zone(self):
        zone = self.driver.get_zone("example.com.")

        sent = PowerDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/servers/localhost/zones/example.com.")

        self.assertEqual(zone.id, "example.com.")
        self.assertEqual(zone.domain, "example.com")
        self.assertIsNone(zone.type)
        self.assertIsNone(zone.ttl)

    def test_list_record_types(self):
        result = self.driver.list_record_types()
        self.assertEqual(len(result), 23)

    def test_list_records(self):
        records = self.driver.list_records(self.test_zone)

        sent = PowerDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/servers/localhost/zones/example.com.")

        self.assertEqual(len(records), 4)

    def test_list_zones(self):
        zones = self.driver.list_zones()

        sent = PowerDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/servers/localhost/zones")

        self.assertEqual(zones[0].id, "example.com.")
        self.assertEqual(zones[0].domain, "example.com")
        self.assertIsNone(zones[0].type)
        self.assertIsNone(zones[0].ttl)
        self.assertEqual(zones[1].id, "example.net.")
        self.assertEqual(zones[1].domain, "example.net")
        self.assertIsNone(zones[1].type)
        self.assertIsNone(zones[1].ttl)

    def test_update_record(self):
        record = self.driver.update_record(
            self.test_record,
            name="newrecord.example.com",
            type=RecordType.A,
            data="127.0.0.1",
            extra={"ttl": 300},
        )

        sent = PowerDNSMockHttp.history.pop()
        self.assertEqual(sent.method, "PATCH")
        self.assertEqual(sent.url, "/servers/localhost/zones/example.com.")
        rrset = sent.json["rrsets"]
        self.assertEqual(len(rrset), 2)
        self.assertEqual(rrset[0]["name"], "example.com")
        self.assertEqual(rrset[0]["changetype"], "DELETE")
        self.assertEqual(rrset[1]["name"], "newrecord.example.com")
        self.assertEqual(rrset[1]["type"], "A")
        self.assertEqual(rrset[1]["records"][0]["content"], "127.0.0.1")
        self.assertEqual(rrset[1]["changetype"], "REPLACE")

        self.assertIsNone(record.id)
        self.assertEqual(record.hostname, "newrecord.example.com")
        self.assertEqual(record.data, "127.0.0.1")
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.ttl, 300)

    def test_update_record_without_name_keeps_existing_hostname(self):
        record = Record(
            id=None,
            name="www",
            data="192.0.2.1",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            extra={},
        )
        self.driver.update_record(record, data="192.0.2.2", extra={"ttl": 300})
        payload = PowerDNSMockHttp.history.pop().json
        self.assertEqual(payload["rrsets"][0]["name"], "www.example.com")
        self.assertEqual(payload["rrsets"][1]["name"], "www.example.com")

    def test_update_record_ttl_only_preserves_existing_content(self):
        record = Record(
            id=None,
            name="www",
            data="192.0.2.1",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            extra={},
        )

        updated = self.driver.update_record(record, extra={"ttl": 600})

        payload = PowerDNSMockHttp.history.pop().json
        self.assertEqual(payload["rrsets"][-1]["records"][0]["content"], "192.0.2.1")
        self.assertEqual(updated.data, "192.0.2.1")
        self.assertEqual(updated.ttl, 600)

    def test_update_disabled_record_preserves_disabled_state(self):
        disabled_record = self.driver._to_record(
            {"name": "www.example.com.", "type": "A", "ttl": 300},
            self.test_zone,
            {"content": "192.0.2.1", "disabled": True},
        )
        self.assertTrue(disabled_record.extra["disabled"])

        disabled_record.update(data="192.0.2.2")
        payload = PowerDNSMockHttp.history.pop().json
        self.assertTrue(payload["rrsets"][-1]["records"][0]["disabled"])

        updated_record = self.driver.update_record(disabled_record, data="192.0.2.3")
        self.assertTrue(updated_record.extra["disabled"])
        PowerDNSMockHttp.history.pop()
        updated_record.update(data="192.0.2.4")
        chained_payload = PowerDNSMockHttp.history.pop().json
        self.assertTrue(chained_payload["rrsets"][-1]["records"][0]["disabled"])

    def test_v4_update_preserves_other_values_in_the_rrset(self):
        self.driver.api_root = "/api/v1"
        zone = self.test_zone
        record = Record(
            id=None,
            name="www",
            data="192.0.2.1",
            type=RecordType.A,
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={"disabled": False, "set-ptr": True},
        )
        sibling = Record(
            id=None,
            name="www",
            data="192.0.2.2",
            type=RecordType.A,
            zone=zone,
            driver=self.driver,
            ttl=300,
            extra={"disabled": True},
        )
        with patch.object(self.driver, "list_records", return_value=[record, sibling]):
            with patch.object(self.driver.connection, "request") as request:
                self.driver.update_record(record, data="192.0.2.3")

        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(len(payload["rrsets"]), 1)
        self.assertEqual(
            payload["rrsets"][0]["records"],
            [
                {"content": "192.0.2.2", "disabled": True, "set-ptr": False},
                {"content": "192.0.2.3", "disabled": False, "set-ptr": True},
            ],
        )

    def test_v4_case_only_rename_replaces_rrset_once(self):
        self.driver.api_root = "/api/v1"
        record = Record(
            id=None,
            name="www",
            data="192.0.2.1",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            ttl=300,
        )
        sibling = Record(
            id=None,
            name="www",
            data="192.0.2.2",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            ttl=300,
        )
        with patch.object(self.driver, "list_records", return_value=[record, sibling]):
            with patch.object(self.driver.connection, "request") as request:
                self.driver.update_record(record, name="WWW", data="192.0.2.3")

        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(len(payload["rrsets"]), 1)
        self.assertEqual(payload["rrsets"][0]["changetype"], "REPLACE")
        self.assertEqual(
            [item["content"] for item in payload["rrsets"][0]["records"]],
            ["192.0.2.2", "192.0.2.3"],
        )

    def test_v4_delete_preserves_other_values_in_the_rrset(self):
        self.driver.api_root = "/api/v1"
        record = Record(
            id=None,
            name="www",
            data="192.0.2.1",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            ttl=300,
        )
        sibling = Record(
            id=None,
            name="www",
            data="192.0.2.2",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            ttl=300,
        )
        with patch.object(self.driver, "list_records", return_value=[record, sibling]):
            with patch.object(self.driver.connection, "request") as request:
                self.assertTrue(self.driver.delete_record(record))

        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(payload["rrsets"][0]["changetype"], "REPLACE")
        self.assertEqual(payload["rrsets"][0]["records"][0]["content"], "192.0.2.2")

    def test_update_record_without_extra_preserves_ttl(self):
        record = Record(
            id=None,
            name="www",
            data="192.0.2.1",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            ttl=300,
        )

        updated = self.driver.update_record(record, data="192.0.2.2")

        payload = PowerDNSMockHttp.history.pop().json
        self.assertEqual(payload["rrsets"][-1]["records"][0]["ttl"], 300)
        self.assertEqual(payload["rrsets"][-1]["records"][0]["content"], "192.0.2.2")
        self.assertEqual(updated.ttl, 300)

    def test_v4_uses_rooted_names_for_all_record_operations(self):
        self.driver.api_root = "/api/v1"
        with patch.object(self.driver.connection, "request", return_value=Mock()) as request:
            self.driver.create_record(
                name="www.example.com.",
                zone=self.test_zone,
                type=RecordType.A,
                data="192.0.2.2",
                extra={"ttl": 300},
            )
            create_payload = json.loads(request.call_args.kwargs["data"])
            self.assertEqual(create_payload["rrsets"][0]["name"], "www.example.com.")

            with patch.object(self.driver, "list_records", return_value=[self.test_record]):
                self.driver.update_record(
                    record=self.test_record,
                    name="www.example.com.",
                    type=RecordType.A,
                    data="192.0.2.3",
                    extra={"ttl": 300},
                )
            update_payload = json.loads(request.call_args.kwargs["data"])
            self.assertEqual(update_payload["rrsets"][0]["changetype"], "DELETE")
            self.assertEqual(update_payload["rrsets"][0]["name"], "example.com.")
            self.assertEqual(update_payload["rrsets"][-1]["changetype"], "REPLACE")
            self.assertEqual(update_payload["rrsets"][-1]["name"], "www.example.com.")

            with patch.object(self.driver, "list_records", return_value=[self.test_record]):
                self.driver.delete_record(self.test_record)
            delete_payload = json.loads(request.call_args.kwargs["data"])
            self.assertEqual(delete_payload["rrsets"][0]["name"], "example.com.")

    def test_create_root_zone_uses_powerdns_root_id(self):
        with patch.object(self.driver.connection, "request", return_value=Mock()):
            zone = self.driver.create_zone(".", extra={"nameservers": ["ns.example."]})
        self.assertEqual(zone.id, "=2E")
        self.assertEqual(zone.domain, ".")

    def test_update_zone(self):
        with self.assertRaises(NotImplementedError):
            self.driver.update_zone(self.test_zone, "example.net")

    # Test some error conditions

    def test_create_existing_zone(self):
        PowerDNSMockHttp.type = "EXISTS"
        extra = {"nameservers": ["ns1.example.com", "ns2.example.com"]}
        with self.assertRaises(ZoneAlreadyExistsError):
            self.driver.create_zone("example.com", extra=extra)

    def test_get_missing_zone(self):
        PowerDNSMockHttp.type = "MISSING"
        with self.assertRaises(ZoneDoesNotExistError):
            self.driver.get_zone("example.com.")

    def test_delete_missing_record(self):
        PowerDNSMockHttp.type = "MISSING"
        self.assertFalse(self.test_record.delete())

    def test_delete_missing_zone(self):
        PowerDNSMockHttp.type = "MISSING"
        self.assertFalse(self.test_zone.delete())


class PowerDNSMockHttp(MockHttp):
    fixtures = DNSFileFixtures("powerdns")
    keep_history = True
    base_headers = {"content-type": "application/json"}

    def _servers_localhost_zones(self, method, url, body, headers):
        if method == "GET":
            # list_zones()
            body = self.fixtures.load("list_zones.json")
        elif method == "POST":
            # create_zone()
            # Don't bother with a fixture for this operation, because we do
            # nothing with the parsed body anyway.
            body = ""
        else:
            raise NotImplementedError("Unexpected method: %s" % method)
        return (httplib.OK, body, self.base_headers, httplib.responses[httplib.OK])

    def _servers_localhost_zones_example_com_(self, method, *args, **kwargs):
        if method == "GET":
            # list_records()
            body = self.fixtures.load("list_records.json")
        elif method == "PATCH":
            # create/update/delete_record()
            # Don't bother with a fixture for these operations, because we do
            # nothing with the parsed body anyway.
            body = ""
        elif method == "DELETE":
            # delete_zone()
            return (
                httplib.NO_CONTENT,
                "",
                self.base_headers,
                httplib.responses[httplib.NO_CONTENT],
            )
        else:
            raise NotImplementedError("Unexpected method: %s" % method)
        return (httplib.OK, body, self.base_headers, httplib.responses[httplib.OK])

    def _servers_localhost_zones_EXISTS(self, method, url, body, headers):
        # create_zone() is a POST. Raise on all other operations to be safe.
        if method != "POST":
            raise NotImplementedError("Unexpected method: %s" % method)
        payload = json.loads(body)
        domain = payload["name"]
        body = json.dumps({"error": "Domain '%s' already exists" % domain})
        return (
            httplib.UNPROCESSABLE_ENTITY,
            body,
            self.base_headers,
            "Unprocessable Entity",
        )

    def _servers_localhost_zones_example_com__MISSING(self, *args, **kwargs):
        return (
            httplib.UNPROCESSABLE_ENTITY,
            "Could not find domain",
            self.base_headers,
            "Unprocessable Entity",
        )


if __name__ == "__main__":
    sys.exit(unittest.main())
