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

from libcloud.test import MockHttp
from libcloud.dns.types import RecordType
from libcloud.utils.py3 import httplib
from libcloud.test.secrets import DNS_PARAMS_LINODE
from libcloud.dns.drivers.linode import LinodeDNSDriver, LinodeDNSDriverV4
from libcloud.test.file_fixtures import DNSFileFixtures


class LinodeTests(unittest.TestCase):
    def setUp(self):
        LinodeDNSDriverV4.connectionCls.conn_class = LinodeMockHttpV4
        LinodeMockHttpV4.type = None
        LinodeMockHttpV4.history.clear()
        self.driver = LinodeDNSDriver(*DNS_PARAMS_LINODE)

    def test_correct_class_is_used(self):
        self.assertIsInstance(self.driver, LinodeDNSDriverV4)

    def test_unknown_api_version(self):
        self.assertRaises(NotImplementedError, LinodeDNSDriver, "foo", api_version="2.0")

    def test_removed_api_version(self):
        self.assertRaises(NotImplementedError, LinodeDNSDriver, "foo", api_version="3.0")

    def test_list_zones(self):
        zones = self.driver.list_zones()

        sent = LinodeMockHttpV4.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v4/domains")

        self.assertEqual(len(zones), 3)
        zone = zones[0]
        self.assertEqual(zone.id, "123")
        self.assertEqual(zone.domain, "test.com")
        self.assertEqual(zone.ttl, 300)
        self.assertEqual(zone.extra["soa_email"], "admin@test.com")

    def test_list_records(self):
        zone = self.driver.list_zones()[0]
        records = self.driver.list_records(zone)

        sent = LinodeMockHttpV4.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v4/domains/123/records")

        self.assertEqual(len(records), 6)
        record = records[0]
        self.assertEqual(record.id, "123")
        self.assertEqual(record.data, "mail.test.com")
        self.assertEqual(record.ttl, 300)

    def test_ns_relative_name_equal_to_zone_remains_relative(self):
        zone = self.driver.list_zones()[0]
        item = {
            "id": 99,
            "type": "NS",
            "name": zone.domain,
            "target": "ns.example.net",
            "port": 0,
            "weight": 0,
            "priority": 0,
            "service": None,
            "protocol": None,
            "tag": None,
            "ttl_sec": 300,
            "created": "2020-10-16T07:56:41",
            "updated": "2020-10-16T07:56:41",
        }

        driver = self.driver
        assert isinstance(driver, LinodeDNSDriverV4)
        record = driver._to_record(item, zone)

        self.assertEqual(record.name, zone.domain)
        self.assertEqual(record.hostname, "test.com.test.com")

    def test_get_zone(self):
        zone = self.driver.get_zone("123")

        sent = LinodeMockHttpV4.history.pop()
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v4/domains/123")

        self.assertEqual(zone.id, "123")
        self.assertEqual(zone.domain, "test.com")
        self.assertEqual(zone.extra["soa_email"], "admin@test.com")

    def test_get_zone_not_found(self):
        LinodeMockHttpV4.type = "ZONE_DOES_NOT_EXIST"
        with self.assertRaises(Exception):
            self.driver.get_zone("123")

    def test_get_record_A_RECORD(self):
        LinodeMockHttpV4.type = "A_RECORD"
        record = self.driver.get_record("123", "123")

        # [0] /v4/domains/123/records/123
        # [1] /v4/domains/123
        sent = LinodeMockHttpV4.history.pop(0)
        self.assertEqual(sent.method, "GET")
        self.assertEqual(sent.url, "/v4/domains/123/records/123")

        self.assertEqual(record.id, "123")
        self.assertEqual(record.name, "test.example.com")
        self.assertEqual(record.type, "A")

    def test_get_record_MX_RECORD(self):
        LinodeMockHttpV4.type = "MX_RECORD"
        record = self.driver.get_record("123", "123")
        self.assertEqual(record.id, "123")
        self.assertEqual(record.data, "mail.example.com")
        self.assertEqual(record.type, "MX")

    def test_list_records_preserves_CAA_tag(self):
        zone = self.driver.list_zones()[0]
        records = self.driver.list_records(zone)
        caa_record = next(record for record in records if record.type == RecordType.CAA)
        self.assertEqual(caa_record.extra["tag"], "issue")

    def test_create_zone(self):
        domain = "example.com"
        ttl = 300
        extra = {"soa_email": "admin@example.com"}
        zone = self.driver.create_zone(domain=domain, ttl=ttl, extra=extra)

        sent = LinodeMockHttpV4.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/v4/domains")
        self.assertEqual(sent.json["domain"], domain)
        self.assertEqual(sent.json["ttl_sec"], ttl)
        self.assertEqual(sent.json["soa_email"], extra["soa_email"])

        self.assertEqual(zone.ttl, 300)
        self.assertEqual(zone.domain, "example.com")
        self.assertEqual(zone.extra["soa_email"], "admin@example.com")

    def test_create_zone_accepts_axfr_ips(self):
        LinodeMockHttpV4.type = "CREATE_ZONE_AXFR_IPS"
        domain = "example.com"
        ttl = 300
        extra = {
            "soa_email": "admin@example.com",
            "axfr_ips": ["192.0.2.10", "198.51.100.11"],
        }
        zone = self.driver.create_zone(domain=domain, ttl=ttl, extra=extra)
        self.assertEqual(zone.extra["axfr_ips"], extra["axfr_ips"])

    def test_create_record(self):
        zone = self.driver.list_zones()[0]
        name = "test"
        type = RecordType.A
        data = "200.150.100.50"
        record = self.driver.create_record(name, zone, type, data)

        sent = LinodeMockHttpV4.history.pop()
        self.assertEqual(sent.method, "POST")
        self.assertEqual(sent.url, "/v4/domains/123/records")
        self.assertEqual(sent.json["name"], name)
        self.assertEqual(sent.json["type"], "A")
        self.assertEqual(sent.json["target"], data)

        self.assertEqual(record.id, "123")
        self.assertEqual(record.name, name)
        self.assertEqual(record.type, "A")
        self.assertEqual(record.data, data)

    def test_create_record_PTR(self):
        zone = self.driver.list_zones()[0]
        LinodeMockHttpV4.type = "PTR_RECORD"
        record = self.driver.create_record("10", zone, RecordType.PTR, "host.example.com")
        self.assertEqual(record.type, "PTR")

    def test_update_zone(self):
        zone = self.driver.list_zones()[0]
        domain = "example.com"
        ttl = 300
        extra = {"description": "Testing", "soa_email": "admin@example.com"}
        updated_zone = self.driver.update_zone(zone, domain, ttl=ttl, extra=extra)

        sent = LinodeMockHttpV4.history.pop()
        self.assertEqual(sent.method, "PUT")
        self.assertEqual(sent.url, "/v4/domains/123")
        self.assertEqual(sent.json["domain"], domain)
        self.assertEqual(sent.json["ttl_sec"], ttl)
        self.assertEqual(sent.json["soa_email"], extra["soa_email"])
        self.assertEqual(sent.json["description"], extra["description"])

        self.assertEqual(updated_zone.domain, domain)
        self.assertEqual(updated_zone.ttl, ttl)
        self.assertEqual(updated_zone.extra["soa_email"], extra["soa_email"])
        self.assertEqual(updated_zone.extra["description"], extra["description"])

    def test_update_record(self):
        LinodeMockHttpV4.type = "A_RECORD"
        record = self.driver.get_record("123", "123")
        name = "test"
        data = "200.150.100.50"
        extra = {"ttl_sec": 3600}
        updated = self.driver.update_record(record, name=name, data=data, extra=extra)

        sent = LinodeMockHttpV4.history.pop()
        self.assertEqual(sent.method, "PUT")
        self.assertEqual(sent.url, "/v4/domains/123/records/123")
        self.assertEqual(sent.json["name"], name)
        self.assertEqual(sent.json["target"], data)
        self.assertEqual(sent.json["ttl_sec"], extra["ttl_sec"])

        self.assertEqual(updated.name, name)
        self.assertEqual(updated.ttl, extra["ttl_sec"])
        self.assertEqual(updated.data, data)

    def test_delete_zone(self):
        zone = self.driver.list_zones()[0]
        self.assertTrue(self.driver.delete_zone(zone))

        sent = LinodeMockHttpV4.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, "/v4/domains/123")

    def test_delete_record(self):
        zone = self.driver.list_zones()[0]
        record = self.driver.list_records(zone)[0]
        self.assertTrue(self.driver.delete_record(record))

        sent = LinodeMockHttpV4.history.pop()
        self.assertEqual(sent.method, "DELETE")
        self.assertEqual(sent.url, "/v4/domains/123/records/123")


class LinodeMockHttpV4(MockHttp):
    fixtures = DNSFileFixtures("linode_v4")
    keep_history = True

    def _v4_domains(self, method, url, body, headers):
        if method == "GET":
            body = self.fixtures.load("list_zones.json")
            return (httplib.OK, body, {}, httplib.responses[httplib.OK])
        if method == "POST":
            body = self.fixtures.load("create_zone.json")
            return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v4_domains_CREATE_ZONE_AXFR_IPS(self, method, url, body, headers):
        payload = json.loads(body)
        self.assertEqual(payload["axfr_ips"], ["192.0.2.10", "198.51.100.11"])
        body = self.fixtures.load("create_zone_axfr_ips.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v4_domains_123_records(self, method, url, body, headers):
        if method == "GET":
            body = self.fixtures.load("list_records.json")
            return (httplib.OK, body, {}, httplib.responses[httplib.OK])
        if method == "POST":
            body = self.fixtures.load("create_record.json")
            return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v4_domains_123_records_PTR_RECORD(self, method, url, body, headers):
        payload = json.loads(body)
        self.assertEqual(payload["type"], "PTR")
        self.assertEqual(payload["target"], "host.example.com")
        body = self.fixtures.load("create_record_ptr.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v4_domains_123(self, method, url, body, headers):
        if method == "GET":
            body = self.fixtures.load("get_zone.json")
            return (httplib.OK, body, {}, httplib.responses[httplib.OK])
        if method == "PUT":
            body = self.fixtures.load("update_zone.json")
            return (httplib.OK, body, {}, httplib.responses[httplib.OK])
        if method == "DELETE":
            return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v4_domains_123_ZONE_DOES_NOT_EXIST(self, method, url, body, headers):
        body = '{ "errors":[{"reason":"Not found"}]}'
        return (httplib.NOT_FOUND, body, {}, httplib.responses[httplib.NOT_FOUND])

    def _v4_domains_123_A_RECORD(self, method, url, body, headers):
        body = self.fixtures.load("get_zone.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v4_domains_123_MX_RECORD(self, method, url, body, headers):
        body = self.fixtures.load("get_zone.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v4_domains_123_records_123_A_RECORD(self, method, url, body, headers):
        if method == "GET":
            body = self.fixtures.load("get_record_A.json")
            return (httplib.OK, body, {}, httplib.responses[httplib.OK])
        if method == "PUT":
            body = self.fixtures.load("update_record.json")
            return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v4_domains_123_records_123_MX_RECORD(self, method, url, body, headers):
        body = self.fixtures.load("get_record_MX.json")
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])

    def _v4_domains_123_records_123(self, method, url, body, headers):
        return (httplib.OK, body, {}, httplib.responses[httplib.OK])


if __name__ == "__main__":
    sys.exit(unittest.main())
