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
from unittest import mock

from libcloud.test import MockHttp, LibcloudTestCase
from libcloud.dns.base import Zone, Record
from libcloud.dns.types import RecordType, ZoneDoesNotExistError, ZoneAlreadyExistsError
from libcloud.utils.py3 import httplib
from libcloud.test.file_fixtures import DNSFileFixtures
from libcloud.dns.drivers.rcodezero import RcodeZeroDNSDriver


class RcodeZeroDNSTestCase(LibcloudTestCase):
    def setUp(self):
        RcodeZeroDNSDriver.connectionCls.conn_class = RcodeZeroDNSMockHttp
        RcodeZeroDNSMockHttp.type = None
        self.driver = RcodeZeroDNSDriver("mysecret")

        self.test_zone = Zone(
            id="example.at",
            domain="example.at",
            driver=self.driver,
            type="master",
            ttl=None,
            extra={},
        )
        self.test_record = Record(
            id=None,
            name="",
            data="192.0.2.1",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            extra={},
        )

    def test_create_record(self):
        record = self.test_zone.create_record(
            name="newrecord", type=RecordType.A, data="192.0.5.4", extra={"ttl": 86400}
        )
        self.assertEqual(record.id, None)
        self.assertEqual(record.name, "newrecord")
        self.assertEqual(record.data, "192.0.5.4")
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.ttl, 86400)

    def test_update_record_with_omitted_fields_preserves_existing_values(self):
        self.driver.list_records = lambda zone: []
        with mock.patch.object(self.driver.connection, "request") as request:
            updated = self.driver.update_record(self.test_record, extra={"ttl": 600})

        self.assertEqual(updated.name, self.test_record.name)
        self.assertEqual(updated.type, self.test_record.type)
        self.assertEqual(updated.data, self.test_record.data)
        self.assertEqual(updated.ttl, 600)

        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(request.call_args.kwargs["method"], "PATCH")
        self.assertEqual(payload[0]["name"], "example.at.")
        self.assertEqual(payload[0]["type"], "A")
        self.assertEqual(payload[0]["records"], [{"content": "192.0.2.1"}])

    def test_partial_extra_update_preserves_disabled_flag(self):
        record = self.test_record
        record.extra = {"disabled": True}
        self.driver.list_records = lambda zone: []

        with mock.patch.object(self.driver.connection, "request") as request:
            self.driver.update_record(record, extra={"ttl": 600})

        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(payload[0]["ttl"], 600)
        self.assertEqual(payload[0]["records"], [{"content": record.data, "disabled": True}])

    def test_update_record_with_explicit_fqdn_normalizes_name(self):
        record = Record(
            id=None,
            name="www",
            data="192.0.2.9",
            type=RecordType.A,
            zone=self.test_zone,
            driver=self.driver,
            extra={},
        )
        self.driver.list_records = lambda zone: []
        with mock.patch.object(self.driver.connection, "request") as request:
            updated = self.driver.update_record(record, name=record.fqdn, data="192.0.2.10")

        self.assertEqual(updated.name, "www")
        self.assertEqual(updated.hostname, "www.example.at")

        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(request.call_args.kwargs["method"], "PATCH")
        self.assertEqual(payload[0]["name"], "www.example.at.")
        self.assertEqual(payload[0]["type"], "A")
        self.assertEqual(payload[0]["records"], [{"content": "192.0.2.10"}])

    def test_create_record_from_newly_created_zone_uses_rooted_owner(self):
        with mock.patch.object(self.driver.connection, "request"):
            zone = self.driver.create_zone("new.example.at")

        self.driver.list_records = lambda zone: []
        with mock.patch.object(self.driver.connection, "request") as request:
            self.driver.create_record("www", zone, RecordType.A, "192.0.2.1")

        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(payload[0]["name"], "www.new.example.at.")

    def test_create_zone(self):
        extra = {"masters": ["193.0.2.2"]}
        zone = self.driver.create_zone("example.at", type="slave", extra=extra)
        self.assertEqual(zone.id, "example.at.")
        self.assertEqual(zone.domain, "example.at")
        self.assertEqual(zone.type, "slave")
        self.assertEqual(zone.ttl, None)

    def test_delete_record(self):
        self.assertTrue(self.test_record.delete())

    def test_delete_zone(self):
        self.assertTrue(self.test_zone.delete())

    def test_get_record(self):
        record = self.driver.get_record("example.at.", "12345")
        self.assertEqual(record, None)

    def test_get_zone(self):
        zone = self.driver.get_zone("example.at")
        self.assertEqual(zone.id, "example.at")
        self.assertEqual(zone.domain, "example.at")
        self.assertEqual(zone.type, "master")
        self.assertEqual(zone.ttl, None)

    def test_list_record_types(self):
        result = self.driver.list_record_types()
        self.assertEqual(len(result), 25)

    def test_list_records(self):
        records = self.driver.list_records(self.test_zone)
        self.assertEqual(len(records), 4)

    def test_update_preserves_relative_name_ending_in_zone(self):
        zone = Zone(id="zone", domain="example.at", type="master", ttl=0, driver=self.driver)
        record = Record(
            id="old-id",
            name="www.example.at.example.at.",
            type=RecordType.A,
            data="192.0.2.1",
            zone=zone,
            driver=self.driver,
        )
        with mock.patch.object(self.driver, "list_records", return_value=[record]):
            with mock.patch.object(self.driver.connection, "request"):
                updated = self.driver.update_record(record, data="192.0.2.2")
        self.assertEqual(updated.name, "www.example.at")
        self.assertEqual(updated.hostname, "www.example.at.example.at")

    def test_list_records_does_not_normalize_provider_name_twice(self):
        items = [
            {
                "name": "www.example.at.example.at.",
                "type": "A",
                "ttl": 300,
                "records": [{"content": "192.0.2.1", "disabled": False}],
            }
        ]
        records = self.driver._to_records(items, self.test_zone)
        self.assertEqual(records[0].name, "www.example.at")
        self.assertEqual(records[0].hostname, "www.example.at.example.at")
        self.assertEqual(records[0].fqdn, "www.example.at.example.at.")

    def test_delete_one_value_from_apex_a_rrset(self):
        rrset = {
            "name": "example.at.",
            "type": "A",
            "ttl": 300,
            "records": [
                {"content": "192.0.2.1", "disabled": False},
                {"content": "192.0.2.2", "disabled": False},
            ],
        }

        listed_zones = []

        def list_apex_records(zone):
            listed_zones.append(zone)
            return self.driver._to_records([rrset], zone)

        self.driver.list_records = list_apex_records
        payload = self.driver._to_patchrequest(
            self.test_zone.id,
            self.test_record,
            "",
            RecordType.A,
            self.test_record.data,
            {},
            "delete",
        )

        self.assertEqual(payload[0]["changetype"], "update")
        self.assertEqual(payload[0]["records"], [{"content": "192.0.2.2", "disabled": False}])
        self.assertEqual(len(listed_zones), 1)
        self.assertEqual(listed_zones[0].domain, self.test_zone.domain)

    def test_create_apex_record_with_none_name_builds_apex_rrset(self):
        self.driver.list_records = lambda zone: []
        payload = self.driver._to_patchrequest(
            self.test_zone.id, None, None, RecordType.A, "192.0.2.10", {}, "add"
        )
        self.assertEqual(payload[0]["name"], "example.at.")

    def test_list_zones(self):
        zones = self.driver.list_zones()
        self.assertEqual(zones[0].id, "example1.at")
        self.assertEqual(zones[0].domain, "example1.at")
        self.assertEqual(zones[0].type, "slave")
        self.assertEqual(zones[0].ttl, None)
        self.assertEqual(zones[0].extra["masters"][0], "193.0.2.2")
        self.assertEqual(zones[0].extra["serial"], 20180411)
        self.assertEqual(zones[1].id, "example2.at")
        self.assertEqual(zones[1].domain, "example2.at")
        self.assertEqual(zones[1].type, "master")
        self.assertEqual(zones[1].ttl, None)

    def test_update_record(self):
        record = self.driver.update_record(
            self.test_record,
            name="newrecord",
            type=RecordType.A,
            data="127.0.0.1",
            extra={"ttl": 300},
        )
        self.assertEqual(record.id, "430059068a39501b8df5a577b1e46ad7")
        self.assertEqual(record.name, "newrecord")
        self.assertEqual(record.data, "127.0.0.1")
        self.assertEqual(record.type, RecordType.A)
        self.assertEqual(record.ttl, 300)

    # test issue #2042
    def test_add_other_type_to_existing_record(self):
        payload = self.driver._to_patchrequest(
            self.test_record.zone.id,
            self.test_record,
            "aaaaexisting",
            RecordType.A,
            "127.0.0.1",
            {"ttl": 300},
            "update",
        )
        self.assertEqual(payload[0]["name"], "aaaaexisting.example.at.")
        self.assertEqual(payload[0]["type"], RecordType.A)
        self.assertEqual(payload[0]["ttl"], 300)
        self.assertEqual(payload[0]["changetype"], "update")
        expected_record = [{"content": "127.0.0.1"}]
        self.assertEqual(payload[0]["records"], expected_record)

    def test_update_zone(self):
        with self.assertRaises(NotImplementedError):
            self.driver.update_zone(self.test_zone, "example.at")

    #    # Test some error conditions

    def test_create_existing_zone(self):
        RcodeZeroDNSMockHttp.type = "EXISTS"
        extra = {"masters": ["193.0.2.2"]}
        with self.assertRaises(ZoneAlreadyExistsError):
            self.driver.create_zone("example1.at", type="slave", extra=extra)

    def test_get_missing_zone(self):
        RcodeZeroDNSMockHttp.type = "MISSING"
        with self.assertRaises(ZoneDoesNotExistError):
            self.driver.get_zone("example.com")

    def test_delete_missing_zone(self):
        RcodeZeroDNSMockHttp.type = "MISSING"
        self.assertFalse(self.test_zone.delete())


class RcodeZeroDNSMockHttp(MockHttp):
    fixtures = DNSFileFixtures("rcodezero")
    base_headers = {"content-type": "application/json"}

    def _api_v2_zones(self, method, url, body, headers):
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

    def _api_v2_zones_example_at(self, method, *args, **kwargs):
        if method == "GET":
            # list_records()
            body = self.fixtures.load("get_zone_details.json")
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

    def _api_v2_zones_example_at__rrsets(self, method, *args, **kwargs):
        return self._api_v2_zones_example_at_rrsets(method, *args, **kwargs)

    def _api_v2_zones_example_at_rrsets(self, method, *args, **kwargs):
        if method == "GET":
            # list_records()
            body = self.fixtures.load("list_records.json")
        elif method == "PATCH":
            # create/update/delete_record()
            # Don't bother with a fixture for these operations, because we do
            # nothing with the parsed body anyway.
            body = ""
        else:
            raise NotImplementedError("Unexpected method: %s" % method)
        return (httplib.OK, body, self.base_headers, httplib.responses[httplib.OK])

    def _api_v2_zones_EXISTS(self, method, url, body, headers):
        # create_zone() is a POST. Raise on all other operations to be safe.
        if method != "POST":
            raise NotImplementedError("Unexpected method: %s" % method)
        payload = json.loads(body)
        domain = payload["domain"]
        body = json.dumps({"error": "Domain '%s' already exists" % domain})
        return (
            httplib.UNPROCESSABLE_ENTITY,
            body,
            self.base_headers,
            "Unprocessable Entity",
        )

    def _api_v2_zones_example_com_MISSING(self, *args, **kwargs):
        return (
            httplib.NOT_FOUND,
            '{"status": "failed","message": "Zone not found"}',
            self.base_headers,
            "Unprocessable Entity",
        )

    def _api_v2_zones_example_at_MISSING(self, *args, **kwargs):
        return (
            httplib.NOT_FOUND,
            '{"status": "failed","message": "Zone not found"}',
            self.base_headers,
            "Unprocessable Entity",
        )


if __name__ == "__main__":
    sys.exit(unittest.main())
