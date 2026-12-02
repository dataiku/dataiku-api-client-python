from .metrics import AgentBucketedMetricsFetchResults
from ..dss.future import DSSFuture
from ._utils import dku_quote_fn, _format_list
from .risk import RiskAssessment
from .operations import Operation
from .alerting import AlertConfiguration, AlertConfigurationListItem, MetricAlertConfigurationBuilder, AgentReviewAlertConfigurationBuilder


class AgentFilter(object):
    """
    Agent filter accepted by search, metric retrieval and bulk action methods.

    Within each criterion, an agent can match any value (OR). When several criteria
    are set, the agent must match all of them (AND). This also applies to scopes.
    """

    NO_TAGS = "__NO_TAGS__"

    DISCOVERY_FOUND = "FOUND"
    DISCOVERY_NOT_FOUND = "NOT_FOUND"
    DISCOVERY_MANUALLY_ADDED = "MANUALLY_ADDED"

    RISK_SIGNED_OFF = "SIGNED_OFF"
    RISK_NOT_SIGNED_OFF = "NOT_SIGNED_OFF"

    STATE_DISCOVERED = "DISCOVERED"
    STATE_MANAGED = "MANAGED"
    STATE_IGNORED = "IGNORED"
    STATE_ARCHIVED = "ARCHIVED"

    OWNERSHIP_MY_AGENTS = "MY_AGENTS"
    OWNERSHIP_NO_OWNER = "NO_OWNER"

    def __init__(self):
        self.text_filter = None
        self.agent_ids = None
        self.scope_ids = None
        self.platform_types = None
        self.platform_ids = None
        self.discovery_statuses = None
        self.risk_sign_offs = None
        self.tags = None
        self.states = None
        self.favorites = None
        self.ownership = None
        self.dynamic_fields = None

    def with_text_filter(self, text_filter):
        """
        Matches the supplied text against searchable agent metadata.

        :param str text_filter: text to search for
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.text_filter = text_filter
        return self

    def with_agent_ids(self, *agent_ids):
        """
        Selects agents with one of these IDs.

        The same agent ID can exist on several platforms. Use :meth:`with_platform_ids`
        to restrict the search to a specific platform.

        Without a platform filter, this example searches all platforms for agents
        with ID ``support-agent``:

        .. code-block:: python

            from dataikuapi import AgentFilter

            agents = client.list_agents(
                agent_filter=AgentFilter().with_agent_ids("support-agent")
            )

        With a platform filter, this example selects the agent with ID ``support-agent``
        on the platform whose ID is ``production``:

        .. code-block:: python

            agents = client.list_agents(
                agent_filter=AgentFilter().with_platform_ids("production").with_agent_ids("support-agent")
            )

        :param str agent_ids: one or more agent IDs
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.agent_ids = list(agent_ids)
        return self

    def with_scope_ids(self, *scope_ids):
        """
        Selects agents in any of the supplied scopes.

        :param str scope_ids: one or more scope IDs
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.scope_ids = list(scope_ids)
        return self

    def with_platform_types(self, *platform_types):
        """
        Selects agents on any of the supplied provider types.

        :param str platform_types: one or more provider types, such as Dataiku or Bedrock
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.platform_types = list(platform_types)
        return self

    def with_platform_ids(self, *platform_ids):
        """
        Selects agents on any of the supplied platforms.

        :param str platform_ids: one or more platform IDs, rather than display names
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.platform_ids = list(platform_ids)
        return self

    def with_discovery_statuses(self, *discovery_statuses):
        """
        Selects agents by their discovery status.

        :param str discovery_statuses: one or more of FOUND, NOT_FOUND, or MANUALLY_ADDED
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.discovery_statuses = list(discovery_statuses)
        return self

    def with_risk_sign_offs(self, *risk_sign_offs):
        """
        Selects agents according to risk-assessment validation.

        :param str risk_sign_offs: SIGNED_OFF, NOT_SIGNED_OFF, or both
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.risk_sign_offs = list(risk_sign_offs)
        return self

    def with_tags(self, *tags):
        """
        Selects agents with any supplied tag. Use NO_TAGS to select untagged agents.

        :param str tags: one or more tag names, or AgentFilter.NO_TAGS
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.tags = list(tags)
        return self

    def with_states(self, *states):
        """
        Selects agents by their Agent Management state, regardless of whether they are
        enabled or disabled on their remote platform.

        :param str states: one or more of DISCOVERED, MANAGED, IGNORED, or ARCHIVED
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.states = list(states)
        return self

    def with_favorites(self, favorites=True):
        """
        Filters on the authenticated user's favorite agents.

        Use a personal API key to access the same favorites as in DSS. A non-personal
        API key does not use the favorites of its creator or impersonated user.

        :param bool favorites: True for favorites, False for non-favorites, None to remove this criterion
        :rtype: AgentFilter
        """
        self.favorites = favorites
        return self

    def with_ownership(self, *ownership):
        """
        Selects agents by owner.

        MY_AGENTS matches agents owned by the authenticated user or one of their groups.
        NO_OWNER matches agents without an owner. Use ``user:<login>`` or ``group:<name>``
        for an explicit owner, subject to user and group visibility restrictions.

        :param str ownership: one or more of OWNERSHIP_MY_AGENTS, OWNERSHIP_NO_OWNER,
            ``user:<login>`` or ``group:<name>``
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        self.ownership = list(ownership)
        return self

    def with_dynamic_field(self, field_name, *values):
        """
        Selects agents whose dynamic field matches any supplied value.

        Values are exact matches expressed as strings. Calls for different fields are
        combined with AND. Repeating this method for the same field replaces its values.

        :param str field_name: name of a configured dynamic field
        :param str values: accepted field values; omit to remove the criterion for this field
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentFilter`
        """
        if self.dynamic_fields is None:
            self.dynamic_fields = {}
        self.dynamic_fields[field_name] = list(values)
        return self

    def _as_dict(self):
        return {
            name: value for name, value in (
                ("textFilter", self.text_filter),
                ("agentId", self.agent_ids),
                ("scopeId", self.scope_ids),
                ("platformType", self.platform_types),
                ("platformName", self.platform_ids),
                ("discoveryStatus", self.discovery_statuses),
                ("riskSignOff", self.risk_sign_offs),
                ("tags", self.tags),
                ("state", self.states),
                ("favorites", self.favorites),
                ("ownership", self.ownership),
                ("dynamicFields", self.dynamic_fields),
            ) if value is not None
        }


class Agent(object):
    """
    A monitored Agent Management agent.

    Do not create this directly, use :meth:`dataikuapi.agentmanagement.platform.Platform.get_agent`.
    """

    def __init__(self, client, platform_id, agent_id):
        self.client = client
        self.platform_id = platform_id
        self.agent_id = agent_id

    @property
    def id(self):
        return self.agent_id

    def __repr__(self):
        return "<Agent platform_id=%r id=%r>" % (self.platform_id, self.agent_id)

    def get_status(self):
        """
        Returns status information about this agent.

        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentStatus`
        """
        light = self.client._perform_json("GET", self._path())
        heavy = self.client._perform_json("GET", self._path("status"))
        return AgentStatus(self.client, self.platform_id, self.agent_id, light, heavy)

    def get_settings(self):
        """
        Returns the settings of this agent.

        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentSettings`
        """
        settings = self.client._perform_json("GET", self._path("settings"))
        return AgentSettings(self.client, self.platform_id, self.agent_id, settings)

    def list_alert_configurations(self, as_type="listitems"):
        """
        Lists alert configurations defined on this agent. Configurations inherited from
        other levels are not included.

        :param str as_type: "listitems"/"listitem" returns list items; "objects"/"object" returns handles of :class:`dataikuapi.agentmanagement.alerting.AlertConfiguration`
        :returns: a list - see ``as_type`` for more information
        :rtype: list
        """
        path = self._path("alert-configurations")
        configurations = self.client._perform_json("GET", path)
        return _format_list([AlertConfigurationListItem(self.client, configuration, path) for configuration in configurations], as_type)

    def new_alert_configuration(self, type="metric", name=None):
        """
        Creates a builder for a new alert configuration on this agent.

        Configure the returned builder, then call its ``create()`` method to submit it.

        :param str type: ``metric`` or ``agent_review``
        :param str name: optional display name
        :rtype: MetricAlertConfigurationBuilder or AgentReviewAlertConfigurationBuilder
        """
        if type == "metric":
            return MetricAlertConfigurationBuilder(self.client, self._path("alert-configurations"), name)
        if type == "agent_review":
            return AgentReviewAlertConfigurationBuilder(self.client, self._path("alert-configurations"), name)
        raise ValueError("Unsupported alert configuration type: %r" % (type,))

    def get_alert_configuration(self, configuration_id):
        """
        Returns a handle to an alert configuration defined on this agent.

        :param str configuration_id: configuration ID
        :rtype: :class:`dataikuapi.agentmanagement.alerting.AlertConfiguration`
        """
        return AlertConfiguration(self.client, self._path("alert-configurations"), configuration_id)

    def list_applicable_alert_configurations(self):
        """
        Lists global, platform, matching scope, and agent alert configurations applicable to this agent.

        Configurations apply independently, without overriding one another. Disabled and incomplete configurations
        are included; edit each configuration where it was defined.

        Each result contains ``configuration``, its location in ``loc``, and ``latestEvaluation`` when available,
        even if no alert has opened. An unavailable evaluation does not mean that the alert condition has returned to normal.
        Evaluation results may include shared ``breachProgress`` and policy-specific ``diagnostics``, identified by ``type``.
        Timestamps are in milliseconds since the Unix epoch.

        :rtype: list of :class:`dataikuapi.agentmanagement.alerting.AlertConfigurationListItem`
        """
        configurations = self.client._perform_json("GET", self._path("applicable-alert-configurations"))
        return [AlertConfigurationListItem(self.client, configuration) for configuration in configurations]

    def evaluate_alerts(self, mode="DUE"):
        """
        Queues alert evaluation for this agent.

        Evaluation runs in the background, even when scheduled evaluation is disabled.
        The ``DUE`` mode processes pending metric intervals up to the configured catch-up limit.

        The forced modes mark affected alerts as invalid in the history. Replacement alerts
        have new IDs, even if the values are unchanged. Acknowledgements stay on the original
        alerts and are not copied to replacements.

        Both forced modes can read older data to check consecutive threshold violations.
        Missing observations in the requested intervals prevent their correction. Missing
        older observations also prevent correction if there are too few consecutive threshold
        violations to determine the severity. Agent review alerts always evaluate the latest
        eligible review run, regardless of the mode.

        :param str mode: ``DUE`` to evaluate pending intervals; ``FORCE_LATEST`` to evaluate
            the latest completed eligible interval again; or ``FORCE_CATCH_UP`` to do this
            for the configured number of recent intervals
        :returns: number of agents included in the queued request
        :rtype: int
        """
        response = self.client._perform_json("POST", self._path("actions/evaluate-alerts"), params={"mode": mode})
        return response["queuedAgentCount"]

    def delete(self):
        """Deletes the agent."""
        self.client._perform_empty("DELETE", self._path())

    def start_disable(self, allow_destructive=False):
        """
        Starts disabling this agent on its remote platform.

        :param bool allow_destructive: accept an irreversible disable operation, including permanent deletion of
            remote resources (default: False). If False, the server rejects irreversible operations.

        This method returns before the operation completes. Call ``wait_for_result()`` on the returned operation to wait.

        :returns: the Agent Management operation tracking the activation change
        :rtype: :class:`dataikuapi.agentmanagement.operations.Operation`
        """
        response = self.client._perform_json("POST", self._path("actions/disable"), params={"allowDestructive": allow_destructive})
        return Operation(self.client, self.platform_id, response["operation"]["id"], self.agent_id)

    def start_enable(self):
        """
        Starts enabling this agent on its remote platform.

        This method returns before the operation completes. Call ``wait_for_result()`` on the returned operation to wait.

        :returns: the Agent Management operation tracking the activation change
        :rtype: :class:`dataikuapi.agentmanagement.operations.Operation`
        """
        response = self.client._perform_json("POST", self._path("actions/enable"))
        return Operation(self.client, self.platform_id, response["operation"]["id"], self.agent_id)

    def setup_monitoring(self, run_first_fetch=True, include_in_uptime_tests=False, **kwargs):
        """
        Enables monitoring for this agent and creates its monitoring resources.

        For multiple agents, prefer a single call to :meth:`dataikuapi.agentmanagement.platform.Platform.setup_monitoring`
        to set them up in one call. Administration rights are required on this agent.

        :param boolean run_first_fetch: whether to launch the initial data fetch (default: True)
        :param boolean include_in_uptime_tests: whether to include this agent in supported uptime tests (default: False)
        :param str project_key: optional project in which to create monitoring resources
        :param str connection_name: optional connection for managed monitoring datasets
        :param str partitioning: optional time partitioning, ``NONE`` or ``DAY``
        :returns: setup results containing ``configuredAgentIds`` and ``warnings``; check warnings if the agent could not be configured
        :rtype: dict
        """
        return self.client.get_platform(self.platform_id).setup_monitoring([self], run_first_fetch=run_first_fetch,
                                                                 include_in_uptime_tests=include_in_uptime_tests, **kwargs)

    # def get_history(self, from_timestamp=None, to_timestamp=None, field_query=None, event_types=None, triggers=None):
    #     """
    #     Returns the agent change history.
    #
    #     The server streams matching events and this method returns them as a single list.
    #
    #     :param int from_timestamp: optional inclusive lower timestamp bound, in milliseconds since the Unix epoch
    #     :param int to_timestamp: optional inclusive upper timestamp bound, in milliseconds since the Unix epoch
    #     :param str field_query: optional case-insensitive search in the labels of changed fields,
    #         for example ``permissions`` or ``scheduled log fetch``. This does not search field
    #         values. Events without a matching changed field are omitted and only matching changes
    #         are included in returned events.
    #     :param list event_types: optional event types among ``CREATED``, ``UPDATED`` and ``DELETED``
    #     :param list triggers: optional triggers among ``EXPLICIT_REQUEST`` and ``SCAN``
    #     :rtype: list of dict
    #     """
    #     return self.client._perform_json("POST", self._path("history/search"), body={
    #         "fromTimestamp": from_timestamp,
    #         "toTimestamp": to_timestamp,
    #         "eventTypes": list(event_types) if event_types is not None else [],
    #         "triggers": list(triggers) if triggers is not None else [],
    #         "fieldQuery": field_query
    #     })

    def get_available_metric_ids(self):
        """
        Lists the metric identifiers supported by this agent and the query methods
        that can return them.

        Each dictionary contains ``id``, ``supportsBuckets`` and ``supportsTimeSeries``, as documented by
        :meth:`dataikuapi.AgentManagementClient.get_available_metric_ids`. Includes configured business KPIs.
        Supported metrics may have no stored data yet.

        :rtype: list of dict
        """
        agent_filter = AgentFilter().with_platform_ids(self.platform_id).with_agent_ids(self.agent_id)
        return self.client.get_available_metric_ids(agent_filter=agent_filter)

    def get_metric_time_series(self, metrics, from_time=None, to_time=None, latest_only=False):
        """
        Returns stored time-series values for this agent.

        ``metrics`` uses the qualified identifiers and compact tabular response documented by
        :meth:`dataikuapi.AgentManagementClient.get_metric_time_series`. This method calls the instance API and restricts the query to this agent.
        Set ``latest_only=True`` and omit both timestamps to get the latest available values.

        :param list metrics: qualified metric identifiers
        :param int or datetime from_time: inclusive lower bound, as epoch milliseconds or a datetime with a timezone;
            required unless ``latest_only=True``
        :param int or datetime to_time: optional exclusive upper bound, as epoch milliseconds or a datetime with a timezone
        :param boolean latest_only: return at most the latest row of each logical series
        :rtype: list of dict
        """
        agent_filter = AgentFilter().with_platform_ids(self.platform_id).with_agent_ids(self.agent_id)
        return self.client.get_metric_time_series(metrics, agent_filter=agent_filter,
                                                       from_time=from_time, to_time=to_time,
                                                       latest_only=latest_only)

    def get_metric_buckets(self, metrics, bucket, from_time=None, to_time=None):
        """
        Returns bucketed metrics for this agent.

        ``metrics`` uses the qualified identifiers, bucket compatibility rules and compact tabular
        response documented by :meth:`dataikuapi.AgentManagementClient.get_metric_buckets`. The agent is selected through the
        global endpoint. Use ``series()`` for the unified table, ``raw_data()`` for the grouped
        response, ``single_series(metric_id)`` for bucket tuples, and ``values_at_time(time)``
        for values in the bucket containing an epoch millisecond timestamp or datetime with a timezone.

        :param list metrics: qualified metric identifiers
        :param str bucket: ``HOUR``, ``DAY``, ``WEEK`` or ``MONTH``
        :param int or datetime from_time: required inclusive lower bound, as epoch milliseconds or a datetime with a timezone
        :param int or datetime to_time: optional exclusive upper bound, as epoch milliseconds or a datetime with a timezone
        :rtype: dataikuapi.agentmanagement.metrics.AgentBucketedMetricsFetchResults
        """
        agent_filter = AgentFilter().with_platform_ids(self.platform_id).with_agent_ids(self.agent_id)
        results = self.client.get_metric_buckets(metrics, bucket, agent_filter=agent_filter,
                                                   from_time=from_time, to_time=to_time)
        return AgentBucketedMetricsFetchResults(results, self.platform_id, self.agent_id)

    def get_uptime_results(self, from_time=None, to_time=None):
        """
        Returns the agent uptime test results.

        Both bounds use ISO-8601 strings with a UTC offset, for example ``2026-10-30T00:00:00Z``.

        :param str from_time: optional inclusive lower time bound
        :param str to_time: optional exclusive upper time bound
        :rtype: list of dict
        """
        return self.client._perform_json("GET", self._path("uptime-results"), params={"from": from_time, "to": to_time})

    # def get_topic_modeling(self, periodicity="QUARTER"):
    #     """
    #     Returns topic-modeling results for the agent.
    #
    #     :param str periodicity: aggregation periodicity
    #     :rtype: dict
    #     """
    #     response = self.client._perform_json("GET", self._path("topic-modeling"), params={"periodicity": periodicity})
    #     return response.get("result")
    #
    # def validate_log_fetch(self, configuration=None):
    #     """
    #     Validates the persisted log-fetch configuration, or the supplied agent configuration, without saving it.
    #
    #     :param dict configuration: optional agent configuration to validate
    #     :returns: True when the configuration is valid
    #     :rtype: boolean
    #     """
    #     body = None if configuration is None else {"configuration": configuration}
    #     response = self.client._perform_json("POST", self._path("log-fetch/actions/validate"), body=body)
    #     return response.get("valid", False)

    def start_diagnostic(self, include_logs=True, include_log_datasets=False, sampling_mode="COUNT",
                         first=False, interaction_count=200, max_interaction_bytes=20 * 1024 * 1024):
        """
        Starts generating an agent diagnostic. Requires agent administrator permissions.

        Includes platform configuration with platform administrator permissions and redacted scan/fetch
        connections with instance administrator permissions. Omissions are explained in ``diag.log``.

        :param bool include_logs: include log files, latest operations and filtered SQLite (default: True)
        :param bool include_log_datasets: include accessible interaction and conversation CSVs (default: False)
        :param str sampling_mode: COUNT, SIZE or ALL (default: COUNT)
        :param bool first: select earliest interactions instead of latest (default: False)
        :param int interaction_count: positive interaction count for COUNT (default: 200)
        :param int max_interaction_bytes: positive interaction CSV byte limit for SIZE (default: 20 MiB).
            Corresponding conversations are added after applying this limit.
        :returns: a future whose result is the diagnostic ID, for :meth:`download_diagnostic`
        :rtype: :class:`dataikuapi.dss.future.DSSFuture`
        """
        response = self.client._perform_json("POST", self._path("diagnostics"), body={
            "includeLogs": include_logs,
            "includeLogDatasets": include_log_datasets,
            "samplingMode": sampling_mode,
            "first": first,
            "interactionCount": interaction_count,
            "maxInteractionBytes": max_interaction_bytes
        })
        return DSSFuture.from_resp(self.client, response)

    def download_diagnostic(self, diagnostic_id):
        """
        Downloads a diagnostic archive. Agent admin rights apply at download and dataset rights at generation only.

        Platform configuration requires platform admin rights. Connection copies require instance admin rights.

        :param str diagnostic_id: ID returned by :meth:`start_diagnostic`'s future
        :returns: a streamed ZIP response; close it after consuming ``iter_content``
        :rtype: :class:`requests.Response`
        """
        return self.client._perform_raw("GET", self._path("diagnostics/%s/archive" % dku_quote_fn(diagnostic_id, safe="")))

    def start_run_uptime_test(self):
        """
        Starts an uptime test for this agent.

        This method returns before the test completes. Call ``wait_for_result()`` on
        the returned operation to wait.

        Requires write access to this agent. The agent must be included in
        uptime tests. The test starts when a platform uptime query slot is available.

        :returns: the operation tracking this agent's uptime test
        :rtype: :class:`dataikuapi.agentmanagement.operations.Operation`
        """
        response = self.client._perform_json("POST", self._path("actions/run-uptime-test"))
        return Operation(self.client, self.platform_id, response["operation"]["id"], self.agent_id)

    def start_fetch_logs(self):
        """
        Starts fetching execution logs for the agent.

        Usage example:

        .. code-block:: python

            agent = client.get_agent("my-platform", "my-agent")
            operation = agent.start_fetch_logs()
            log_fetch_result = operation.wait_for_result()

        This method returns before the operation completes. Call ``wait_for_result()`` on the returned operation to wait.

        :returns: the Agent Management operation tracking the log fetch
        :rtype: :class:`dataikuapi.agentmanagement.operations.Operation`
        """
        response = self.client._perform_json("POST", self._path("actions/fetch-logs"))
        return Operation(self.client, self.platform_id, response["operation"]["id"], self.agent_id)

    def start_fetch_platform_operational_metrics(self):
        """
        Starts fetching platform operational metrics for the agent.

        Usage example:

        .. code-block:: python

            agent = client.get_agent("my-platform", "my-agent")
            operation = agent.start_fetch_platform_operational_metrics()
            metrics_fetch_result = operation.wait_for_result()

        This method returns before the operation completes. Call ``wait_for_result()`` on the returned operation to wait.

        :returns: the Agent Management operation tracking the platform operational metrics fetch
        :rtype: :class:`dataikuapi.agentmanagement.operations.Operation`
        """
        response = self.client._perform_json("POST", self._path("actions/fetch-platform-operational-metrics"))
        return Operation(self.client, self.platform_id, response["operation"]["id"], self.agent_id)

    def create_external_agent(self, project_key, name):
        """
        Creates a DSS external agent that connects to this monitored agent.

        :param str project_key: project in which to create the external agent
        :param str name: name of the external agent
        :returns: a reference to the created DSS object
        :rtype: dict
        """
        return self.client._perform_json("POST", self._path("actions/create-external-agent"), body={"projectKey": project_key, "name": name})

    def list_operations(self, as_type="listitems", current_only=False, operation_types=None, statuses=None, triggers=None,
                        from_timestamp=None, to_timestamp=None, limit=None):
        """
        Lists operations launched for this agent.

        :param str as_type: "listitems"/"listitem" returns OperationListItem entries; "objects"/"object" returns Operation handles
        :param boolean current_only: whether to return only queued or running operations
        :param list operation_types: operation types
        :param list statuses: operation statuses
        :param list triggers: operation triggers
        :param int from_timestamp: optional inclusive lower timestamp bound, in milliseconds since the Unix epoch
        :param int to_timestamp: optional exclusive upper timestamp bound, in milliseconds since the Unix epoch
        :param int limit: maximum number of returned operations, defaults to 1000, up to 10000
        :returns: operations and a ``has_more`` flag indicating whether additional operations matched
        :rtype: :class:`dataikuapi.agentmanagement.operations.OperationSearchResult`
        """
        return self.client.list_operations(
            agent_filter=AgentFilter().with_platform_ids(self.platform_id).with_agent_ids(self.agent_id),
            operation_types=operation_types,
            statuses=statuses,
            triggers=triggers,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp,
            limit=limit,
            current_only=current_only,
            as_type=as_type)

    def get_operation(self, operation_id):
        """
        Returns a handle to an operation for this agent.

        :param str operation_id: identifier of the operation
        :rtype: :class:`dataikuapi.agentmanagement.operations.Operation`
        """
        return Operation(self.client, self.platform_id, operation_id, self.agent_id)

    def get_risk_assessment(self):
        """
        Returns the risk assessment of this agent.

        :rtype: :class:`dataikuapi.agentmanagement.risk.RiskAssessment`
        """
        assessment = self.client._perform_json("GET", self._path("risk-assessment"))
        return RiskAssessment(self.client, self.platform_id, self.agent_id, assessment)

    def set_risk_assessment_signed_off(self, signed_off):
        """
        Sets whether the current risk assessment is validated.

        :param boolean signed_off: True to validate the assessment, False to remove its validation
        :returns: the updated risk assessment
        :rtype: :class:`dataikuapi.agentmanagement.risk.RiskAssessment`
        """
        if not isinstance(signed_off, bool):
            raise TypeError("signed_off must be a boolean")
        assessment = self.client._perform_json("POST" if signed_off else "DELETE", self._path("risk-assessment/sign-off"))
        return RiskAssessment(self.client, self.platform_id, self.agent_id, assessment)

    def _path(self, suffix=None):
        path = "/agent-management/platforms/%s/agents/%s" % (
            dku_quote_fn(self.platform_id, safe=""),
            dku_quote_fn(self.agent_id, safe=""))
        if suffix is not None:
            path += "/" + suffix
        return path


class AgentStatus(object):
    """
    The status of a monitored agent.

    Do not create this directly, use :meth:`dataikuapi.agentmanagement.agent.Agent.get_status`.
    """
    def __init__(self, client, platform_id, agent_id, light, heavy):
        self.client = client
        self.platform_id = platform_id
        self.agent_id = agent_id
        self.light = light
        self.heavy = heavy

    def get_light(self):
        """
        Gets the 'light' (summary) status of this agent.

        :rtype: dict
        """
        return self.light

    def get_heavy(self):
        """
        Gets the 'heavy' (full) status of this agent.

        :rtype: dict
        """
        return self.heavy

    @property
    def platform_activation_state(self):
        """
        Returns ``UNKNOWN``, ``ENABLED`` or ``DISABLED`` according to the last known state on the
        remote platform.

        :rtype: str
        """
        return self.light.get("platformActivationState", "UNKNOWN")


class AgentSettings(object):
    """
    The settings of a monitored agent.

    Do not create this directly, use :meth:`dataikuapi.agentmanagement.agent.Agent.get_settings`.
    """
    def __init__(self, client, platform_id, agent_id, settings):
        self.client = client
        self.platform_id = platform_id
        self.agent_id = agent_id
        self.settings = settings

    def get_raw(self):
        """
        Returns the raw settings of this agent.

        An agent editor can change ``configuration["agentOwner"]``.
        Use ``{"user": "login"}`` to assign a user, ``{"group": "name"}`` to assign a group,
        or ``None`` to remove the owner. Then call :meth:`save`. The owner can read the agent even without an explicit read permission.
        Write, administration and risk-management rights come from permission entries.

        .. code-block:: python

            settings = agent.get_settings()
            settings.get_raw()["configuration"]["agentOwner"] = {"group": "agent-operators"}
            settings.save()

        :rtype: dict
        """
        return self.settings

    def save(self):
        """
        Saves the settings of this agent, checking ``fetchedRevision`` read by ``get_settings``.

        Remove ``fetchedRevision`` from :meth:`get_raw` or set it to ``None`` to save without a revision check.

        Transferring ownership preserves the previous owner's read access through an
        explicit permission entry. Other explicit rights remain unchanged.

        :returns: the saved settings
        :rtype: :class:`dataikuapi.agentmanagement.agent.AgentSettings`
        """
        body = dict(self.settings)
        body["fetchedRevision"] = self.settings.get("fetchedRevision")
        path = "/agent-management/platforms/%s/agents/%s/settings" % (dku_quote_fn(self.platform_id, safe=""), dku_quote_fn(self.agent_id, safe=""))
        self.settings = self.client._perform_json("PUT", path, body=body)
        return self


class AgentListItem(dict):
    """An agent listing entry returned by the client's or platform's ``list_agents`` method."""

    def __init__(self, client, data):
        super(AgentListItem, self).__init__(data)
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
    def name(self):
        """The listing entry's name."""
        return self.get("displayName")

    @property
    def display_name(self):
        """The listing entry's display name."""
        return self.get("displayName")

    @property
    def tags(self):
        """The listing entry's tags."""
        return self.get("tags")

    @property
    def type(self):
        """The agent type."""
        return self.get("type")

    @property
    def state(self):
        """The agent state."""
        return self.get("state")

    @property
    def description(self):
        """The agent description."""
        return self.get("description")

    def to_agent(self):
        """Return a :class:`Agent` handle without making an API call."""
        return Agent(self.client, self.platform_id, self.id)

    def _to_object(self):
        return self.to_agent()
