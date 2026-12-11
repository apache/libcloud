Amazon EC2 Driver Documentation
===============================

`Amazon Elastic Compute Cloud (EC2)`_ is one of the oldest IaaS service
providers out there and a central part of Amazon.com's cloud computing
platform, Amazon Web Services (AWS).

.. figure:: /_static/images/provider_logos/aws.png
    :align: center
    :width: 300
    :target: https://aws.amazon.com/ec2/

It allows users to rent virtual servers in more than 15 regions such as:

* US East (Northern Virginia) Region
* US East (Ohio) Region
* US West (Oregon) Region
* US West (Northern California) Region
* GovCloud (US) Region
* Canada (Central) Region
* EU West (Ireland) Region
* EU West (London) Region
* EU Central (Frankfurt) Region
* Asia Pacific (Singapore) Region
* Asia Pacific (Sydney) Region
* Asia Pacific (Tokyo) Region
* Asia Pacific (Seoul) Region
* Asia Pacific (Mumbai) Region
* China (Beijing) Region
* South America (Sao Paulo) Region

Note that pricing information is not available for China (Beijing)
region.

Driver capabilities
-------------------

The EC2 driver operates in the region selected when the driver is created.
The provider matrix lists standard methods supported by each driver; the table
below adds EC2-specific details. Method names refer to ``BaseEC2NodeDriver``.
Support statuses describe the Libcloud interface: ``Full`` means the listed
capability is available through the stated interface, ``Partial`` indicates a
limitation, and ``Extension`` means a provider-specific interface is required.

.. list-table:: EC2 driver capabilities
   :header-rows: 1
   :widths: 20 18 22 40

   * - Capability
     - Support Status
     - Interface
     - Details
   * - Instance types
     - Partial
     - ``list_sizes``
     - Reads the bundled instance type catalog for the driver's region rather
       than querying EC2. The returned price is the Linux rate from Libcloud's
       pricing data when available.
   * - AMIs
     - Full
     - ``list_images``
     - Queries EC2 in the driver's region. Use ``ex_owner``, ``ex_image_ids``,
       or ``ex_filters`` to narrow the results.
   * - Availability zones
     - Full
     - ``list_locations``
     - Lists the available zones that EC2 reports for the driver's region; it
       does not list AWS regions.
   * - Spot Instances
     - Extension
     - ``create_node`` options
     - Pass the EC2-specific option ``ex_spot=True`` to request a Spot Instance.
       Optionally set ``ex_spot_max_price``.
   * - Starting and stopping
     - Full
     - Standard methods
     - Uses ``start_node`` and ``stop_node``. The older ``ex_start_node`` and
       ``ex_stop_node`` names are aliases kept for compatibility.

Using temporary security credentials
------------------------------------

Since Libcloud 0.14.0, all the Amazon drivers support using temporary
security credentials.

Temporary credentials can be used by passing ``token`` argument to the driver
constructor in addition to the access and secret key. In this case ``token``
represents a temporary session token, access key represents temporary
access key and secret key represents a temporary secret key.

For example:

.. literalinclude:: /examples/compute/ec2/temporary_credentials.py
   :language: python

For more information, please refer to the `Using Temporary Security
Credentials`_ section of the official documentation.

Examples
--------

Allocate, Associate, Disassociate, and Release an Elastic IP
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. literalinclude:: /examples/compute/create_ec2_node_and_associate_elastic_ip.py
   :language: python

Create a general purpose SSD volume
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. literalinclude:: /examples/compute/ec2/create_general_purpose_ssd_volume.py
   :language: python

Create a provisioned IOPS volume
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. literalinclude:: /examples/compute/ec2/create_provisioned_iops_volume.py
   :language: python

API Docs
--------

.. autoclass:: libcloud.compute.drivers.ec2.BaseEC2NodeDriver
    :members:
    :inherited-members:

.. _`Amazon Elastic Compute Cloud (EC2)`: https://aws.amazon.com/ec2/
.. _`Using Temporary Security Credentials`: http://docs.aws.amazon.com/STS/latest/UsingSTS/using-temp-creds.html
