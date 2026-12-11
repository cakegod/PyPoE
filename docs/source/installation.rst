Installing PyPoE
==============================================================================

PyPoE requires Python 3.11 or newer. Install it into a virtual environment
using pip and Git:

.. code-block:: sh

    python -m pip install "git+https://github.com/Project-Path-of-Exile-Wiki/PyPoE.git"

This installs the ``pypoe`` command and the legacy ``pypoe_exporter``,
``pypoe_fetch``, and ``pypoe_schema_import`` launchers.
The archived desktop UI is not part of the supported installation workflow.

Working from a checkout
------------------------------------------------------------------------------

Install `uv <https://docs.astral.sh/uv/getting-started/installation/>`_, then
run the following from the repository root:

.. code-block:: sh

    uv sync --locked
    uv run --locked pytest -q
    uv run --locked pypoe unique Widowhail

To build a source distribution and a wheel, run ``uv build``.
