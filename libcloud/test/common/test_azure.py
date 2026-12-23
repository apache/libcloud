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
import hmac
import base64
import unittest
from hashlib import sha256

from libcloud.test import LibcloudTestCase
from libcloud.common.azure import AzureConnection, _canonical_header_sort_key


class AzureConnectionTestCase(LibcloudTestCase):
    def setUp(self):
        self.conn = AzureConnection("user", "key")

    def test_content_length_is_used_if_set(self):
        headers = {"content-length": "123"}
        method = "PUT"

        values = self.conn._format_special_header_values(headers, method)

        self.assertEqual(values[2], "123")

    def test_content_length_is_blank_if_new_api_version(self):
        headers = {}
        method = "PUT"
        self.conn.API_VERSION = "2018-11-09"

        values = self.conn._format_special_header_values(headers, method)

        self.assertEqual(values[2], "")

    def test_content_length_is_zero_if_write_and_old_api_version(self):
        headers = {}
        method = "PUT"
        self.conn.API_VERSION = "2011-08-18"

        values = self.conn._format_special_header_values(headers, method)

        self.assertEqual(values[2], "0")

    def test_content_length_is_blank_if_read_and_old_api_version(self):
        headers = {}
        method = "GET"
        self.conn.API_VERSION = "2011-08-18"

        values = self.conn._format_special_header_values(headers, method)

        self.assertEqual(values[2], "")

    def test_x_ms_headers_are_sorted_the_way_the_service_sorts_them(self):
        # Azure Storage puts "_" before digits and skips hyphens unless they break a tie,
        # unlike Python's code point order.
        names = [
            "x-ms-version",
            "x-ms-meta-data1",
            "x-ms-meta-data_1",
            "x-ms-meta-data0",
            "x-ms-ver-sion",
            "x-ms-versio",
            "x-ms-meta-b",
        ]

        self.assertEqual(
            sorted(names, key=_canonical_header_sort_key),
            [
                "x-ms-meta-b",
                "x-ms-meta-data_1",
                "x-ms-meta-data0",
                "x-ms-meta-data1",
                "x-ms-versio",
                "x-ms-version",
                "x-ms-ver-sion",
            ],
        )

    def test_signature_covers_metadata_headers_in_the_service_order(self):
        headers = {"x-ms-meta-data1": "a", "x-ms-meta-data_1": "b", "x-ms-version": "2018-11-09"}
        string_to_sign = "\n".join(
            ["GET"]
            + [""] * 11
            + [
                "x-ms-meta-data_1:b",
                "x-ms-meta-data1:a",
                "x-ms-version:2018-11-09",
                "/account/container/blob",
            ]
        )
        digest = hmac.new(b"secret", string_to_sign.encode("utf-8"), digestmod=sha256).digest()

        signature = self.conn._get_azure_auth_signature(
            "GET", headers, {}, "account", "secret", "/container/blob"
        )

        self.assertEqual(signature, "SharedKey user:" + base64.b64encode(digest).decode("utf-8"))


if __name__ == "__main__":
    sys.exit(unittest.main())
