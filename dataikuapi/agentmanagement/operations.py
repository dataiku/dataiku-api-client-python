from ..utils import DataikuException, _ExponentialBackoff
from ._utils import dku_quote_fn, _format_list


class OperationSearchResult(object):
    """
    Operation search results, up to the requested limit.

    .. attribute:: operations

        Matching operations, as listing entries or handles according to ``as_type``.

        :type: list of :class:`OperationListItem` or list of :class:`Operation`

    .. attribute:: has_more

        Whether additional operations matched; use more specific filters to retrieve them.

        :type: bool

    If :attr:`has_more` is True, use more specific filters to retrieve other matching operations.
    Do not create this directly; use :meth:`dataikuapi.AgentManagementClient.list_operations`, :meth:`dataikuapi.agentmanagement.platform.Platform.list_operations`
    or :meth:`dataikuapi.agentmanagement.agent.Agent.list_operations`.
    """
    def __init__(self, client, response, as_type="listitems"):
        operations = response["operations"]
        self.operations = _format_list([OperationListItem(client, operation) for operation in operations], as_type)
        self.has_more = response["hasMore"]


class Operation(object):
    """
    An Agent Management asynchronous operation.

    Do not create this directly. Start an asynchronous Agent Management action or use
    :meth:`dataikuapi.agentmanagement.platform.Platform.get_operation` or :meth:`dataikuapi.agentmanagement.agent.Agent.get_operation`.
    """
    def __init__(self, client, platform_id, operation_id, agent_id=None):
        self.client = client
        self.platform_id = platform_id
        self.operation_id = operation_id
        self.agent_id = agent_id

    @property
    def id(self):
        return self.operation_id

    def __repr__(self):
        return "<Operation platform_id=%r agent_id=%r id=%r>" % (self.platform_id, self.agent_id, self.operation_id)

    def get_status(self, include_logs=False):
        """
        Returns status information and, when requested, available logs for this operation.

        Log lines are available through :attr:`OperationStatus.logs`. They are omitted
        when the caller cannot read them, no log is available, or ``include_logs=False``.

        :param boolean include_logs: whether to retrieve operation logs (default: False)
        :rtype: :class:`dataikuapi.agentmanagement.operations.OperationStatus`
        """
        status = self.client._perform_json("GET", self._path(), params={"includeLogs": include_logs})
        return OperationStatus(self.client, self.platform_id, self.operation_id, status)

    def get_result(self):
        """
        Returns the operation result and available logs.

        The returned dictionary includes a ``logs`` entry with the log lines. This entry
        is None if the caller cannot read the logs or no log is available. If the operation has no result data, the dictionary contains only
        ``logs``. If neither result data nor logs are available, this returns None.

        :rtype: dict or None
        """
        response = self.client._perform_json("GET", self._path("result"))
        result = response.get("result")
        logs = response.get("logs")
        if result is not None or logs is not None:
            result = dict(result or {})
            result["logs"] = logs
        return result

    def wait_for_completion(self, no_fail=False):
        """
        Waits until this operation finishes, fails, or is aborted.

        Polling omits logs. Use :meth:`get_status` with ``include_logs=True`` to retrieve them.

        :param boolean no_fail: if False, raises an exception when the operation fails or is aborted
        :returns: the final operation status
        :rtype: :class:`dataikuapi.agentmanagement.operations.OperationStatus`
        """
        successful_statuses = ["FINISHED", "FINISHED_WITH_WARNINGS"]
        terminal_statuses = successful_statuses + ["FAILED", "ABORTED"]
        backoff = _ExponentialBackoff()
        status = self.get_status()
        status_name = status.get_raw().get("status")
        while status_name not in terminal_statuses:
            backoff.sleep_next()
            status = self.get_status()
            status_name = status.get_raw().get("status")

        if no_fail or status_name in successful_statuses:
            return status

        error_message = status.get_raw().get("errorMessage")
        details = ": %s" % error_message if error_message else ""
        raise DataikuException("Agent Management operation %s returned status %s%s" % (self.operation_id, status_name, details))

    def wait_for_result(self):
        """
        Waits for this operation to complete successfully and returns its result.

        :returns: the completed operation result and available logs, as returned by :meth:`get_result`
        :rtype: dict or None
        """
        self.wait_for_completion()
        return self.get_result()

    def abort(self):
        """Requests cancellation of the operation."""
        self.client._perform_empty("POST", self._path("actions/abort"))

    def _path(self, suffix=None):
        if self.agent_id is None:
            path = "/agent-management/platforms/%s/operations/%s" % (
                dku_quote_fn(self.platform_id, safe=""),
                dku_quote_fn(self.operation_id, safe=""))
        else:
            path = "/agent-management/platforms/%s/agents/%s/operations/%s" % (
                dku_quote_fn(self.platform_id, safe=""),
                dku_quote_fn(self.agent_id, safe=""),
                dku_quote_fn(self.operation_id, safe=""))
        if suffix is not None:
            path += "/" + suffix
        return path


class OperationStatus(object):
    """
    The status of an Agent Management asynchronous operation.

    Do not create this directly, use :meth:`dataikuapi.agentmanagement.operations.Operation.get_status`.
    """
    def __init__(self, client, platform_id, operation_id, status):
        self.client = client
        self.platform_id = platform_id
        self.operation_id = operation_id
        self.status = status

    @property
    def logs(self):
        """
        The operation's log lines, or None if unavailable, not readable, or not requested.

        The server reads these logs from the operation's files, including retained
        rotated files. They remain available after a server restart and are deleted
        when the operation is removed from the history.

        :rtype: list of str or None
        """
        return self.status.get("logs")

    def get_raw(self):
        """
        Returns the raw status of this operation.

        :rtype: dict
        """
        return self.status


class OperationListItem(dict):
    """
    Basic information about an operation, with a method to retrieve its Operation handle.
    """

    def __init__(self, client, data):
        super(OperationListItem, self).__init__(data)
        self.client = client

    @property
    def id(self):
        """The listing entry's id."""
        return self["id"]

    @property
    def platform_id(self):
        """The listing entry's platform id."""
        return self.get("infraId")

    @property
    def agent_id(self):
        """The listing entry's agent id."""
        return self.get("agentId")

    @property
    def status(self):
        """The listing entry's status."""
        return self.get("status")

    @property
    def type(self):
        """The listing entry's type."""
        return self.get("type")

    def to_operation(self):
        """Return a :class:`Operation` handle without making an API call."""
        return Operation(self.client, self.platform_id, self.id, self.agent_id)

    def _to_object(self):
        return self.to_operation()
