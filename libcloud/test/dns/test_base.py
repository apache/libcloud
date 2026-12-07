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
import datetime
import tempfile
from unittest.mock import Mock

from libcloud import __version__
from libcloud.test import unittest
from libcloud.dns.base import Zone, Record, DNSDriver
from libcloud.dns.types import RecordType, ZoneNotRelatedError, RecordDoesNotExistError
from libcloud.utils.py3 import assertRegex

MOCK_RECORDS_VALUES = [
    {"id": 1, "name": "www", "type": RecordType.A, "data": "127.0.0.1"},
    {"id": 2, "name": "www", "type": RecordType.AAAA, "data": "2a01:4f8:121:3121::2"},
    # Custom TTL
    {
        "id": 3,
        "name": "www",
        "type": RecordType.A,
        "data": "127.0.0.1",
        "extra": {"ttl": 123},
    },
    # Record without a name
    {"id": 4, "name": "", "type": RecordType.A, "data": "127.0.0.1"},
    {"id": 5, "name": "test1", "type": RecordType.TXT, "data": "test foo bar"},
    # TXT record with quotes
    {"id": 5, "name": "test2", "type": RecordType.TXT, "data": 'test "foo" "bar"'},
    # Records with priority
    {
        "id": 5,
        "name": "",
        "type": RecordType.MX,
        "data": "mx.example.com",
        "extra": {"priority": 10},
    },
    {
        "id": 5,
        "name": "",
        "type": RecordType.SRV,
        "data": "10 3333 example.com",
        "extra": {"priority": 20},
    },
]


class BaseTestCase(unittest.TestCase):
    def setUp(self):
        self.driver = DNSDriver("none", "none")
        self.tmp_file = tempfile.mkstemp()
        self.tmp_path = self.tmp_file[1]
        self.master_zone = Zone(
            id=1, domain="example.com", type="master", ttl=900, driver=self.driver
        )

    def test_zone_helpers(self):
        zone = self.master_zone

        self.assertEqual(zone.prefix(None), "")
        self.assertEqual(zone.hostname(None), "example.com")
        self.assertEqual(zone.fqdn(None), "example.com.")

        for apex in ("", "example.com", "example.com."):
            self.assertEqual(zone.prefix(apex), "")
            self.assertEqual(zone.hostname(apex), "example.com")
            self.assertEqual(zone.fqdn(apex), "example.com.")

        for sub in ("sub", "sub.example.com", "sub.example.com."):
            self.assertEqual(zone.prefix(sub), "sub")
            self.assertEqual(zone.hostname(sub), "sub.example.com")
            self.assertEqual(zone.fqdn(sub), "sub.example.com.")

        self.assertEqual(zone.prefix("www.EXAMPLE.COM."), "www")
        self.assertEqual(zone.prefix("EXAMPLE.COM."), "")

    def test_zone_helpers_without_domain(self):
        zone = Zone(id="zone-id", domain=None, type=None, ttl=None, driver=self.driver)
        self.assertIsNone(zone.domain)
        self.assertIsNone(Zone.rooted(None))
        self.assertEqual(zone.prefix("www"), "www")
        self.assertEqual(zone.hostname("www"), "www")
        self.assertEqual(zone.fqdn("www"), "www.")

    def test_zone_helpers_unrelated(self):
        zone = self.master_zone

        for subname in ("notexample.com", "sub.notexample.com"):
            self.assertEqual(zone.prefix(subname), subname)
            self.assertEqual(zone.hostname(subname), f"{subname}.{zone.domain}")
            self.assertEqual(zone.fqdn(subname), f"{subname}.{zone.domain}.")

        self.assertEqual(zone.prefix("foo.bar"), "foo.bar")
        self.assertEqual(zone.hostname("foo.bar"), "foo.bar.example.com")
        self.assertEqual(zone.fqdn("foo.bar"), "foo.bar.example.com.")

        for func in (zone.prefix, zone.hostname, zone.fqdn):
            for subname in ("notexample.com.", "sub.notexample.com."):
                with self.assertRaises(ZoneNotRelatedError) as ctx:
                    func(subname)

                self.assertEqual(ctx.exception.value, "example.com.")

    def test_record_init(self):
        common = {
            "id": None,
            "name": None,
            "type": RecordType.A,
            "data": "0.0.0.0",
            "zone": self.master_zone,
            "driver": self.master_zone,
        }

        for apex in (None, "", "example.com", "example.com."):
            common["name"] = apex
            r1 = Record(**common)
            self.assertEqual(r1.name, "")
            self.assertEqual(r1.hostname, "example.com")
            self.assertEqual(r1.fqdn, "example.com.")

        for sub in ("sub", "sub.example.com", "sub.example.com."):
            common["name"] = sub
            r2 = Record(**common)
            self.assertEqual(r2.name, "sub")
            self.assertEqual(r2.hostname, "sub.example.com")
            self.assertEqual(r2.fqdn, "sub.example.com.")

        relative_name = Record(
            id=None,
            name="example.com.example.com.",
            type=RecordType.A,
            data="192.0.2.1",
            zone=self.master_zone,
            driver=self.driver,
        )
        self.assertEqual(relative_name.name, "example.com")
        self.assertEqual(relative_name.fqdn, "example.com.example.com.")

    def test_export_zone_to_bind_format_slave_should_throw(self):
        zone = Zone(id=1, domain="example.com", type="slave", ttl=900, driver=self.driver)
        self.assertRaises(ValueError, zone.export_to_bind_format)

    def test_export_zone_to_bind_format_success(self):
        zone = Zone(id=1, domain="example.com", type="master", ttl=900, driver=self.driver)

        mock_records = []

        for values in MOCK_RECORDS_VALUES:
            values = values.copy()
            values["driver"] = self.driver
            values["zone"] = zone
            record = Record(**values)
            mock_records.append(record)

        self.driver.list_records = Mock()
        self.driver.list_records.return_value = mock_records

        now = datetime.datetime.utcnow()

        result = self.driver.export_zone_to_bind_format(zone=zone)
        self.driver.export_zone_to_bind_zone_file(zone=zone, file_path=self.tmp_path)

        with open(self.tmp_path) as fp:
            content = fp.read()

        lines1 = result.split("\n")
        lines2 = content.split("\n")

        date_str = r"{}-{}-{} {}:{}:{}".format(
            now.year,
            zero_pad(now.month),
            zero_pad(now.day),
            zero_pad(now.hour),
            r"\d+",
            r"\d+",
        )
        expected_header = r"; Generated by Libcloud v{} on {} UTC".format(
            __version__,
            date_str,
        )

        self.assertRegex(lines1[0], expected_header)
        self.assertRegex(lines2[0], expected_header)

        for lines in [lines1, lines2]:
            self.assertEqual(len(lines), 2 + 1 + 9)
            assertRegex(self, lines[1], r"\$ORIGIN example\.com\.")
            assertRegex(self, lines[2], r"\$TTL 900")

            assertRegex(self, lines[4], r"www.example.com\.\s+900\s+IN\s+A\s+127\.0\.0\.1")
            assertRegex(
                self,
                lines[5],
                r"www.example.com\.\s+900\s+IN\s+AAAA\s+2a01:4f8:121:3121::2",
            )
            assertRegex(self, lines[6], r"www.example.com\.\s+123\s+IN\s+A\s+127\.0\.0\.1")
            assertRegex(self, lines[7], r"example.com\.\s+900\s+IN\s+A\s+127\.0\.0\.1")
            assertRegex(self, lines[8], r'test1.example.com\.\s+900\s+IN\s+TXT\s+"test foo bar"')
            assertRegex(
                self,
                lines[9],
                r'test2.example.com\.\s+900\s+IN\s+TXT\s+"test \\"foo\\" \\"bar\\""',
            )
            assertRegex(self, lines[10], r"example.com\.\s+900\s+IN\s+MX\s+10\s+mx.example.com")
            assertRegex(
                self,
                lines[11],
                r"example.com\.\s+900\s+IN\s+SRV\s+20\s+10 3333 example.com",
            )

    def test_export_zone_without_zone_ttl_uses_record_ttls_and_mixed_ids(self):
        zone = Zone(id=1, domain="example.com", type="master", ttl=None, driver=self.driver)
        records = [
            Record(
                id="named",
                name="named",
                type=RecordType.A,
                data="192.0.2.2",
                zone=zone,
                driver=self.driver,
                ttl=300,
                extra={},
            ),
            Record(
                id="1",
                name="www",
                type=RecordType.A,
                data="192.0.2.1",
                zone=zone,
                driver=self.driver,
                ttl=60,
                extra={},
            ),
        ]
        self.driver.list_records = Mock(return_value=records)

        output = self.driver.export_zone_to_bind_format(zone)

        self.assertNotIn("$TTL None", output)
        self.assertIn("www.example.com.\t60\tIN\tA\t192.0.2.1", output)
        self.assertIn("named.example.com.\t300\tIN\tA\t192.0.2.2", output)

    def test_get_numeric_id(self):
        values = MOCK_RECORDS_VALUES[0].copy()
        values["driver"] = self.driver
        values["zone"] = self.master_zone
        record = Record(**values)

        record.id = "abcd"
        result = record._get_numeric_id()
        self.assertEqual(result, "abcd")

        record.id = "1"
        result = record._get_numeric_id()
        self.assertEqual(result, 1)

        record.id = "12345"
        result = record._get_numeric_id()
        self.assertEqual(result, 12345)

        record.id = ""
        result = record._get_numeric_id()
        self.assertEqual(result, "")

        record.id = None
        result = record._get_numeric_id()
        self.assertEqual(result, "")

    def test_driver_to_default_id(self):
        data = [
            # name, type, id (expected)
            ("", "A", "A:"),
            ("example.com", "A", "A:"),
            ("example.com.", "A", "A:"),
            ("mail", "MX", "MX:mail"),
            ("mail.example.com", "MX", "MX:mail"),
            ("mail.example.com.", "MX", "MX:mail"),
            ("example.com.example.com.", "A", "A:example.com.example.com."),
            ("www.example.com.example.com.", "A", "A:www.example.com.example.com."),
        ]
        for rname, rtype, rexpect in data:
            rid = self.driver.to_default_id(self.master_zone, rname, rtype)
            self.assertEqual(rid, rexpect)

    def test_driver_from_default_id(self):
        data = [
            # id, name (expected), type (expected)
            ("A", "", "A"),
            ("A:", "", "A"),
            ("A:example.com", "", "A"),
            ("A:example.com.", "", "A"),
            ("MX:mail", "mail", "MX"),
            ("MX:mail.example.com", "mail", "MX"),
            ("MX:mail.example.com.", "mail", "MX"),
            ("A:example.com.example.com.", "example.com", "A"),
            ("A:www.example.com.example.com.", "www.example.com", "A"),
        ]
        for rid, rname, rtype in data:
            rparts = self.driver.from_default_id(self.master_zone, rid)
            self.assertEqual(rparts.name, rname)
            self.assertEqual(rparts.type, rtype)

        for malformed_id in ("A::", "A:mail:extra"):
            with self.assertRaises(RecordDoesNotExistError):
                self.driver.from_default_id(self.master_zone, malformed_id)

    def test_default_id_supports_record_types_with_digits(self):
        parts = self.driver.from_default_id(self.master_zone, "NSEC3PARAM:")
        self.assertEqual(parts.type, "NSEC3PARAM")
        self.assertEqual(parts.name, "")

    def test_default_id_preserves_legacy_relative_zone_equal(self):
        parts = self.driver.from_default_id(
            self.master_zone, "A:example.com", preserve_zone_suffix=True
        )
        self.assertEqual(parts.name, "example.com")

    def test_default_id_preserves_legacy_relative_zone_suffix(self):
        parts = self.driver.from_default_id(
            self.master_zone, "A:www.example.com", preserve_zone_suffix=True
        )
        self.assertEqual(parts.name, "www.example.com")

    def test_root_zone_preserves_root_identity(self):
        zone = Zone(id=".", domain=".", type="master", ttl=None, driver=self.driver)
        self.assertEqual(zone.domain, ".")
        self.assertEqual(zone.fqdn("internal"), "internal.")
        self.assertEqual(zone.prefix("internal."), "internal")


def zero_pad(value: int) -> str:
    if value < 10:
        return "0" + str(value)

    return str(value)


if __name__ == "__main__":
    sys.exit(unittest.main())
