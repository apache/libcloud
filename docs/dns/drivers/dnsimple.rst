DNSimple DNS Driver Documentation
=================================

`DNSimple`_ is a hosted DNS Service Provider that you can use to manage your
domains. Offers both a web interface and an iPhone application for adding and
removing domains and DNS records as well as an HTTP API with various code
libraries and tools.

.. warning::

   This driver is deprecated. It only implements DNSimple API v1, which was
   permanently shut down on May 31, 2018, so requests from this driver cannot
   succeed. Use a supported DNS driver instead.

Instantiating the driver
------------------------

.. literalinclude:: /examples/dns/dnsimple/instantiate_driver.py
   :language: python

API Docs
--------

.. autoclass:: libcloud.dns.drivers.dnsimple.DNSimpleDNSDriver
    :members:
    :inherited-members:

.. _`DNSimple`: https://dnsimple.com/
