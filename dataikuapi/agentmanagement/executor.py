class AgentManagementExecutor(object):
    """
    A snapshot of an Agent Management executor's state.

    Do not create this directly, use :meth:`dataikuapi.AgentManagementClient.list_executors`.
    Call that method again to retrieve updated state.
    """

    def __init__(self, data):
        self._data = data

    @property
    def id(self):
        """The opaque executor ID, used to pause or resume this executor.

        :rtype: str
        """
        return self._data["id"]

    @property
    def name(self):
        """The executor's display name.

        :rtype: str
        """
        return self._data["name"]

    @property
    def paused(self):
        """Whether dispatch of new work is paused.

        :rtype: bool
        """
        return self._data["paused"]

    @property
    def active_count(self):
        """The number of work items currently running.

        :rtype: int
        """
        return self._data["activeCount"]

    @property
    def parallelism(self):
        """The maximum number of work items that can run concurrently.

        :rtype: int
        """
        return self._data["parallelism"]

    @property
    def queued_count(self):
        """The number of work items waiting to start.

        :rtype: int
        """
        return self._data["queuedCount"]
