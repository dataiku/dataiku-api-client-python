import base64
import io
import logging
import os.path as osp
import warnings

from . import agent_tool
from . import recipe
from .agent import DSSAgent, DSSAgentListItem
from .agent_skill import DSSAgentSkill, DSSAgentSkillListItem, DSSAgentSkillLoader
from .agent_tool import DSSAgentTool, DSSAgentToolListItem, DSSAgentToolCreator
from .analysis import DSSAnalysis
from .apiservice import DSSAPIService, DSSAPIServiceListItem
from .app import DSSAppManifest
from .codestudio import DSSCodeStudioObject, DSSCodeStudioObjectListItem
from .continuousactivity import DSSContinuousActivity
from .dashboard import DSSDashboard, DSSDashboardListItem, DASHBOARDS_URI_FORMAT
from .dataset import DSSDataset, DSSDatasetListItem, DSSManagedDatasetCreationHelper
from .discussion import DSSObjectDiscussions
from .document_extractor import DocumentExtractor, ManagedFolderDocumentRef, DocumentRef, InlineDocumentRef
from .evaluationcomparison import DSSEvaluationComparison
from .evaluationstore import DSSEvaluationStore
from .flow import DSSProjectFlow
from .future import DSSFuture
from .utils import _validate_ai_explanation_language
from .insight import DSSInsight, DSSInsightListItem, INSIGHTS_URI_FORMAT
from .job import DSSJob, DSSJobListItem, DSSJobWaiter
from .jupyternotebook import DSSJupyterNotebook, DSSJupyterNotebookListItem
from .knowledgebank import DSSKnowledgeBank, DSSKnowledgeBankListItem
from .labeling_task import DSSLabelingTask
from .llm import DSSLLM, DSSLLMConversation, DSSLLMConversationListItem, DSSLLMGuardrailsQuery, DSSLLMListItem, _create_llm_conversation
from .llm_usages import DSSLLMUsage, DSSLLMReplacementResult
from .macro import DSSMacro
from .managedfolder import DSSManagedFolder
from .ml import DSSMLTask, DSSMLTaskQueues
from .mlflow import DSSMLflowExtension
from .modelcomparison import DSSModelComparison
from .modelevaluationstore import DSSModelEvaluationStore
from .notebook import DSSNotebook
from .plugin import DSSPluginUsagesListItem
from .project_standards import DSSProjectStandardsRunReport
from .projectlibrary import DSSLibrary
from .recipe import DSSRecipeListItem, DSSRecipe
from .retrieval_augmented_llm import DSSRetrievalAugmentedLLM, DSSRetrievalAugmentedLLMListItem
from .savedmodel import DSSSavedModel
from .scenario import DSSScenario, DSSScenarioListItem, DSSTestingStatus
from .semantic_model import DSSSemanticModel, DSSSemanticModelListItem
from .sqlnotebook import DSSSQLNotebook, DSSSQLNotebookListItem
from .streaming_endpoint import DSSStreamingEndpoint, DSSStreamingEndpointListItem, \
    DSSManagedStreamingEndpointCreationHelper
from .webapp import DSSWebApp, DSSWebAppListItem
from .wiki import DSSWiki
from ..dss_plugin_mlflow import MLflowHandle
from .agent_review import DSSAgentReview, DSSAgentReviewListItem
from .cobuild import _DSS_objects_to_selected, CobuildUserMessage, DSSCobuildConversation, CobuildAssistantResponse

logger = logging.getLogger(__name__)

class DSSProject(object):
    """
    A handle to interact with a project on the DSS instance.

    .. important::
        Do not create this class directly, instead use :meth:`dataikuapi.DSSClient.get_project`
    """

    def __init__(self, client, project_key):
        self.client = client
        self.project_key = project_key

    def get_summary(self):
        """
        Returns a summary of the project. The summary is a read-only view of some of the state of the project.
        You cannot edit the resulting dict and use it to update the project state on DSS, you must use the other more
        specific methods of this :class:`dataikuapi.dss.project.DSSProject` object

        :returns: a dict containing a summary of the project. Each dict contains at least a **projectKey** field
        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s" % self.project_key)

    def get_project_folder(self):
        """
        Get the folder containing this project

        :rtype: :class:`dataikuapi.dss.projectfolder.DSSProjectFolder`
        """
        data = self.client._perform_json("GET", "/project-folders/locate-project/%s" % self.project_key)
        from .projectfolder import DSSProjectFolder # to handle circular import
        return DSSProjectFolder(self.client, data)

    def move_to_folder(self, folder):
        """
        Moves this project to a project folder

        :param folder: destination folder
        :type folder: :class:`dataikuapi.dss.projectfolder.DSSProjectFolder`
        """
        current_folder = self.get_project_folder()
        current_folder.move_project_to(self.project_key, folder)

    ########################################################
    # Project deletion
    ########################################################

    def delete(self, clear_managed_datasets=False, clear_output_managed_folders=False, clear_job_and_scenario_logs=True, clear_managed_knowledge_banks=False,
               **kwargs):
        """
        Delete the project

        .. attention::
            This call requires an API key with admin rights

        :param bool clear_managed_datasets: Should the data of managed datasets be cleared (defaults to **False**)
        :param bool clear_output_managed_folders: Should the data of managed folders used as outputs of recipes be cleared (defaults to **False**)
        :param bool clear_job_and_scenario_logs: Should the job and scenario logs be cleared (defaults to **True**)
        :param bool clear_managed_knowledge_banks: Should the data of managed knowledge banks be cleared (defaults to **False**)
        :param bool wait: Whether to wait for the deletion to complete (defaults to **True**)

        :return: if `wait` is True, a dict containing messages about the deletion if errors arose. If `wait` is False,
                   a :class:`dataikuapi.dss.future.DSSFuture` tracking the progress of the deletion. Call
                   :meth:`~dataikuapi.dss.future.DSSFuture.wait_for_result` on the returned object
                   to wait for completion (or failure).
        :rtype: dict or :class:`dataikuapi.dss.future.DSSFuture`
        """
        # For backwards compatibility
        if 'drop_data' in kwargs and kwargs['drop_data']:
            clear_managed_datasets = True

        wait = 'wait' not in kwargs or kwargs['wait'] # default for wait is True
        ret = self.client._perform_json(
            "DELETE", "/projects/%s" % self.project_key, params={
                "clearManagedDatasets": clear_managed_datasets,
                "clearOutputManagedFolders": clear_output_managed_folders,
                "clearJobAndScenarioLogs": clear_job_and_scenario_logs,
                "clearManagedKnowledgeBanks": clear_managed_knowledge_banks,
                "wait": wait
            })
        # no need to wait python-side, it's done java-side
        return DSSFuture.from_resp(self.client, ret)

    ########################################################
    # Project export
    ########################################################

    def get_export_stream(self, options=None):
        """
        Return a stream of the exported project

        .. warning::
            You need to close the stream after download. Failure to do so will result in the DSSClient becoming unusable.

        :param dict options: Dictionary of export options (defaults to **{}**).
            The following options are available:

            - **exportUploads** (boolean): Exports the data of Uploaded datasets (default to **False**)
            - **exportManagedFS** (boolean): Exports the data of managed Filesystem datasets (default to **False**)
            - **exportAnalysisModels** (boolean): Exports the models trained in analysis (default to **False**)
            - **exportSavedModels** (boolean): Exports the models trained in saved models (default to **False**)
            - **exportManagedFolders** (boolean): Exports the data of managed folders (default to **False**)
            - **exportAllInputDatasets** (boolean): Exports the data of all input datasets (default to **False**)
            - **exportAllDatasets** (boolean): Exports the data of all datasets (default to **False**)
            - **exportAllInputManagedFolders** (boolean):
              Exports the data of all input managed folders (default to **False**)
            - **exportGitRepository** (boolean): Exports the Git repository history (you must be project admin if a git remote with credentials is configured, defaults to **False**)
            - **exportInsightsData** (boolean): Exports the data of static insights (default to **False**)


        :returns: a stream of the export archive
        :rtype: file-like object
        """
        if options is None:
            options = {}
        return self.client._perform_raw(
            "POST", "/projects/%s/export" % self.project_key, body=options).raw

    def export_to_file(self, path, options=None):
        """
        Export the project to a file

        :param str path: the path of the file in which the exported project should be saved
        :param dict options: Dictionary of export options (defaults to **{}**).
            The following options are available:

            * **exportUploads** (boolean): Exports the data of Uploaded datasets (default to **False**)
            * **exportManagedFS** (boolean): Exports the data of managed Filesystem datasets (default to **False**)
            * **exportAnalysisModels** (boolean): Exports the models trained in analysis (default to **False**)
            * **exportSavedModels** (boolean): Exports the models trained in saved models (default to **False**)
            * **exportModelEvaluationStores** (boolean): Exports the evaluation stores (default to **False**)
            * **exportManagedFolders** (boolean): Exports the data of managed folders (default to **False**)
            * **exportAllInputDatasets** (boolean): Exports the data of all input datasets (default to **False**)
            * **exportAllDatasets** (boolean): Exports the data of all datasets (default to **False**)
            * **exportAllInputManagedFolders** (boolean): \
                Exports the data of all input managed folders (default to **False**)
            * **exportGitRepository** (boolean): Exports the Git repository history (you must be project admin if git contains a remote with credentials, defaults to **False**)
            * **exportInsightsData** (boolean): Exports the data of static insights (default to **False**)
            * **exportPromptStudioHistories** (boolean): Exports the prompt studio execution histories (default to **False**)

        """
        if options is None:
            options = {}
        with open(path, 'wb') as f:
            export_stream = self.client._perform_raw(
                "POST", "/projects/%s/export" % self.project_key, body=options)
            for chunk in export_stream.iter_content(chunk_size=32768):
                if chunk:
                    f.write(chunk)
            f.flush()

    ########################################################
    # Project duplicate
    ########################################################

    def duplicate(self, target_project_key,
                  target_project_name,
                  duplication_mode="MINIMAL",
                  export_analysis_models=True,
                  export_saved_models=True,
                  export_git_repository=None,
                  export_insights_data=True,
                  remapping=None,
                  target_project_folder=None):
        """
        Duplicate the project

        :param str target_project_key: The key of the new project
        :param str target_project_name: The name of the new project
        :param str duplication_mode: can be one of the following values: MINIMAL, SHARING, FULL, NONE (defaults to **MINIMAL**)
        :param bool export_analysis_models: (defaults to **True**)
        :param bool export_saved_models: (defaults to **True**)
        :param bool export_git_repository: (you must be project admin if git contains a remote with credentials, defaults to **True** if authorized)
        :param bool export_insights_data: (defaults to **True**)
        :param dict remapping: dict of connections to be remapped for the new project (defaults to **{}**)
        :param target_project_folder: the project folder where to put the duplicated project (defaults to **None**)
        :type target_project_folder: A :class:`dataikuapi.dss.projectfolder.DSSProjectFolder`
        :returns: A dict containing the original and duplicated project's keys
        :rtype: dict
        """
        if remapping is None:
            remapping = {}
        obj = {
            "targetProjectName": target_project_name,
            "targetProjectKey": target_project_key,
            "duplicationMode": duplication_mode,
            "exportAnalysisModels": export_analysis_models,
            "exportSavedModels": export_saved_models,
            "exportGitRepository": export_git_repository,
            "exportInsightsData": export_insights_data,
            "remapping": remapping
        }
        if target_project_folder is not None:
            obj["targetProjectFolderId"] = target_project_folder.project_folder_id

        ref = self.client._perform_json("POST", "/projects/%s/duplicate/" % self.project_key, body=obj)
        return ref

    ########################################################
    # Project infos
    ########################################################

    def get_metadata(self):
        """
        Get the metadata attached to this project. The metadata contains label, description
        checklists, tags and custom metadata of the project.

        .. note::
            For more information on available metadata, please see https://doc.dataiku.com/dss/api/latest/rest/

        :returns: the project metadata.
        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s/metadata" % self.project_key)

    def set_metadata(self, metadata):
        """
        Set the metadata on this project.

        Usage example:

        .. code-block:: python

            project_metadata = project.get_metadata()
            project_metadata['tags'] = ['tag1','tag2']
            project.set_metadata(project_metadata)

        :param dict metadata: the new state of the metadata for the project. You should only set a metadata object\
            that has been retrieved using the :meth:`get_metadata` call.
        """
        return self.client._perform_empty(
            "PUT", "/projects/%s/metadata" % self.project_key, body=metadata)

    def get_settings(self):
        """
        Gets the settings of this project. This does not contain permissions. See :meth:`get_permissions`

        :returns: a handle to read, modify and save the settings
        :rtype: :class:`dataikuapi.dss.project.DSSProjectSettings`
        """
        ret = self.client._perform_json("GET", "/projects/%s/settings" % self.project_key)
        return DSSProjectSettings(self.client, self.project_key, ret)

    def get_permissions(self):
        """
        Get the permissions attached to this project

        :returns: A dict containing the owner and the permissions, as a list of pairs of group name and permission type
        :rtype: dict
        """
        return self.client._perform_json(
            "GET", "/projects/%s/permissions" % self.project_key)

    def set_permissions(self, permissions):
        """
        Sets the permissions on this project

        Usage example:

        .. code-block:: python

            project_permissions = project.get_permissions()
            project_permissions['permissions'].append({'group':'data_scientists',
                                                        'readProjectContent': True,
                                                        'readDashboards': True})
            project.set_permissions(project_permissions)

        :param dict permissions: a permissions object with the same structure as the one returned by\
            :meth:`get_permissions` call
        """
        return self.client._perform_empty(
            "PUT", "/projects/%s/permissions" % self.project_key, body=permissions)

    def get_interest(self):
        """
        Get the interest of this project. The interest means the number of watchers and the number of stars.

        :returns: a dict object containing the interest of the project with two fields:

            * **starCount**: number of stars for this project
            * **watchCount**: number of users watching this project

        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s/interest" % self.project_key)

    def get_timeline(self, item_count=100):
        """
        Get the timeline of this project. The timeline consists of information about the creation of this project
        (by whom, and when), the last modification of this project (by whom and when), a list of contributors,
        and a list of modifications. This list of modifications contains a maximum of **item_count** elements
        (default to 100). If **item_count** is greater than the real number of modification, **item_count** is adjusted.

        :param int item_count: maximum number of modifications to retrieve in the items list

        :returns: a timeline where the top-level fields are :

            * **allContributors**: all contributors who have been involved in this project
            * **items**: a history of the modifications of the project
            * **createdBy**: who created this project
            * **createdOn**: when the project was created
            * **lastModifiedBy**: who modified this project for the last time
            * **lastModifiedOn**: when this modification took place

        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s/timeline" % self.project_key, params={
            "itemCount": item_count
        })

    def generate_ai_description(self, language="english", purpose="generic", length="medium", save_description=False):
        """
        Generates an AI-powered description for this project.

        This function operates with a two-tier rate limit per license:
            1. Up to 1000 requests per day.
            2. **Throttled Mode:** After the daily limit, the API's response time is slowed.
                Each subsequent call will take approximately 60 seconds to process and return a response.

        Note: The "Generate Metadata" option must be enabled in the AI Services admin settings.

        :param str language: The language of the generated description. Supported languages are "afrikaans", "arabic", "bengali", "bulgarian", "catalan", "chinese", "chinese_traditional", "croatian", "czech", "danish",
            "dutch", "english", "estonian", "finnish", "french", "german", "greek", "gujarati", "hebrew", "hindi", "hungarian", "icelandic", "indonesian", "irish", "italian", "japanese", "korean", "latvian", "lithuanian", "malayalam",
            "marathi", "nepali", "norwegian", "persian", "polish", "portuguese", "romanian", "russian", "serbian", "slovak", "slovenian", "spanish", "swedish", "tamil", "telugu", "thai", "turkish", "ukrainian", "urdu", and "vietnamese"
            (defaults to **english**).
        :param str purpose: The purpose of the generated description. Supported purposes are "generic", "technical", "business_oriented", and "executive" (defaults to **generic**).
        :param str length: The length of the generated description. Supported lengths are "low", "medium", and "high" (defaults to **medium**).
        :param bool save_description: To save the generated description to this project (defaults to **False**).

        :returns: a message upon successful completion of the generated AI description. Only contains one `msg` field. For example, {'msg': 'An example description generated by AI'}
        :rtype: dict
        """
        supported_purposes = {"generic", "technical", "business_oriented", "executive"}
        supported_length = {"low", "medium", "high"}

        _validate_ai_explanation_language(language)
        if purpose not in supported_purposes:
            raise ValueError("Invalid purpose: '{}'. Currently supported purposes: {}.".format(purpose, supported_purposes))
        if length not in supported_length:
            raise ValueError("Invalid length: '{}'. Currently supported lengths: {}.".format(length, supported_length))

        return self.client._perform_json("POST", "/projects/%s/generate-ai-description" % self.project_key, params={
            "language": language,
            "purpose": purpose,
            "length": length,
            "saveDescription": save_description,
        })

    ########################################################
    # Datasets
    ########################################################

    def list_datasets(self, as_type="listitems", include_shared=False, tags=None):
        """
        List the datasets in this project.

        :param str as_type: How to return the list. Supported values are "listitems" and "objects" (defaults to **listitems**).
        :param boolean include_shared: If **True**, also list the datasets from other projects that are shared in this project (defaults to **False**).
        :param list[str] tags: List of tags. The query will only return datasets having one of these tags, but no filter by tags will be applied if tags is set to **None** or to **[]** (defaults to **None**).
        :returns: The list of the datasets. If "as_type" is "listitems",
            each one as a :class:`dataikuapi.dss.dataset.DSSDatasetListItem`. If "as_type" is "objects",
            each one as a :class:`dataikuapi.dss.dataset.DSSDataset`
        :rtype: list
        """
        if tags is None:
            tags = []
        items = self.client._perform_json(
            "GET",
            "/projects/%s/datasets/" % self.project_key,
            params={
                "foreign": include_shared,
                "tags": tags,
            },
        )
        if as_type == "listitems" or as_type == "listitem":
            return [DSSDatasetListItem(self.client, item) for item in items]
        elif as_type == "objects" or as_type == "object":
            return [
                DSSDataset(self.client, item["projectKey"], item["name"])
                for item in items
            ]
        else:
            raise ValueError("Unknown as_type")

    def get_dataset(self, dataset_name):
        """
        Get a handle to interact with a specific dataset

        :param str dataset_name: the name of the desired dataset

        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        return DSSDataset(self.client, self.project_key, dataset_name)

    def create_dataset(self, dataset_name, type,
                       params=None, formatType=None, formatParams=None):
        """
        Create a new dataset in the project, and return a handle to interact with it.

        The precise structure of **params** and **formatParams** depends on the specific dataset
        type and dataset format type. To know which fields exist for a given dataset type and format type,
        create a dataset from the UI, and use :meth:`get_dataset` to retrieve the configuration
        of the dataset and inspect it. Then reproduce a similar structure in the :meth:`create_dataset` call.

        Not all settings of a dataset can be set at creation time (for example partitioning). After creation,
        you'll have the ability to modify the dataset

        :param str dataset_name: the name of the dataset to create. Must not already exist
        :param str type: the type of the dataset
        :param dict params: the parameters for the type, as a python dict (defaults to **{}**)
        :param str formatType: an optional format to create the dataset with (only for file-oriented datasets)
        :param dict formatParams: the parameters to the format, as a python dict (only for file-oriented datasets, default to **{}**)

        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        if params is None:
            params = {}
        if formatParams is None:
            formatParams = {}
        obj = {
            "name": dataset_name,
            "projectKey": self.project_key,
            "type": type,
            "params": params,
            "formatType": formatType,
            "formatParams": formatParams
        }
        self.client._perform_json("POST", "/projects/%s/datasets/" % self.project_key,
                                  body=obj)
        return DSSDataset(self.client, self.project_key, dataset_name)

    def create_upload_dataset(self, dataset_name, connection=None):
        """
        Create a new dataset of type 'UploadedFiles' in the project, and return a handle to interact with it.

        :param str dataset_name: the name of the dataset to create. Must not already exist
        :param str connection: the name of the upload connection (defaults to **None**)

        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        obj = {
            "name": dataset_name,
            "projectKey": self.project_key,
            "type": "UploadedFiles",
            "params": {}
        }
        if connection is not None:
            obj["params"]["uploadConnection"] = connection
        self.client._perform_json("POST", "/projects/%s/datasets/" % self.project_key,
                                  body=obj)
        return DSSDataset(self.client, self.project_key, dataset_name)

    def create_sample_dataset(self, dataset_name, plugin, sample, version=None):
        """
        Create a new dataset of type 'Sample' in the project, and return a handle to interact with it.

        :param str dataset_name: the name of the dataset to create. Must not already exist
        :param str plugin: the name of the plugin used as a reference. Must exist
        :param str sample: the name of the sample component inside the plugin. Must exist
        :param str version: the version of the sample component inside the plugin, if unset, the preferred version of the sample will be created. Optional.

        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        obj = {
            "name": dataset_name,
            "projectKey": self.project_key,
            "type": "Sample_" + plugin + "_" + sample,
            "params": {
                "pluginId": plugin,
                "sampleName": sample
            }
        }
        if version is not None:
            obj["params"].update({"version": version})

        self.client._perform_json("POST", "/projects/%s/datasets/" % self.project_key,
                                  body=obj)
        return DSSDataset(self.client, self.project_key, dataset_name)

    def create_filesystem_dataset(self, dataset_name, connection, path_in_connection):
        """
        Create a new filesystem dataset in the project, and return a handle to interact with it.

        :param str dataset_name: the name of the dataset to create. Must not already exist
        :param str connection: the name of the connection
        :param str path_in_connection: the path of the dataset in the connection

        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        return self.create_fslike_dataset(dataset_name, "Filesystem", connection, path_in_connection)

    def create_s3_dataset(self, dataset_name, connection, path_in_connection, bucket=None):
        """
        Creates a new external S3 dataset in the project and returns a :class:`dataikuapi.dss.dataset.DSSDataset` to
        interact with it.

        The created dataset does not have its format and schema initialized, it is recommended to use
        :meth:`~dataikuapi.dss.dataset.DSSDataset.autodetect_settings` on the returned object

        :param str dataset_name: the name of the dataset to create. Must not already exist
        :param str connection: the name of the connection
        :param str path_in_connection: the path of the dataset in the connection
        :param str bucket: the name of the s3 bucket (defaults to **None**)

        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        extra_params = {}
        if bucket is not None:
            extra_params["bucket"] = bucket
        return self.create_fslike_dataset(dataset_name, "S3", connection, path_in_connection, extra_params)

    def create_gcs_dataset(self, dataset_name, connection, path_in_connection, bucket=None):
        """
        Creates a new external GCS dataset in the project and returns a :class:`dataikuapi.dss.dataset.DSSDataset` to
        interact with it.

        The created dataset does not have its format and schema initialized, it is recommended to use
        :meth:`~dataikuapi.dss.dataset.DSSDataset.autodetect_settings` on the returned object

        :param str dataset_name: the name of the dataset to create. Must not already exist
        :param str connection: the name of the connection
        :param str path_in_connection: the path of the dataset in the connection
        :param str bucket: the name of the GCS bucket (defaults to **None**)

        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        extra_params = {}
        if bucket is not None:
            extra_params["bucket"] = bucket
        return self.create_fslike_dataset(dataset_name, "GCS", connection, path_in_connection, extra_params)

    def create_azure_blob_dataset(self, dataset_name, connection, path_in_connection, container=None):
        """
        Creates a new external Azure dataset in the project and returns a :class:`dataikuapi.dss.dataset.DSSDataset` to
        interact with it.

        The created dataset does not have its format and schema initialized, it is recommended to use
        :meth:`~dataikuapi.dss.dataset.DSSDataset.autodetect_settings` on the returned object

        :param str dataset_name: the name of the dataset to create. Must not already exist
        :param str connection: the name of the connection
        :param str path_in_connection: the path of the dataset in the connection
        :param str container: the name of the storage account container (defaults to **None**)

        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        extra_params = {}
        if container is not None:
            extra_params["container"] = container
        return self.create_fslike_dataset(dataset_name, "Azure", connection, path_in_connection, extra_params)

    def create_fslike_dataset(self, dataset_name, dataset_type, connection, path_in_connection, extra_params=None):
        """
        Create a new file-based dataset in the project, and return a handle to interact with it.

        :param str dataset_name: the name of the dataset to create. Must not already exist
        :param str dataset_type: the type of the dataset
        :param str connection: the name of the connection
        :param str path_in_connection: the path of the dataset in the connection
        :param dict extra_params: a python dict of extra parameters (defaults to **None**)


        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        body = {
            "name": dataset_name,
            "projectKey": self.project_key,
            "type": dataset_type,
            "params": {
                "connection": connection,
                "path": path_in_connection
            }
        }
        if extra_params is not None:
            body["params"].update(extra_params)
        self.client._perform_json("POST", "/projects/%s/datasets/" % self.project_key, body=body)
        return DSSDataset(self.client, self.project_key, dataset_name)

    def create_sql_table_dataset(self, dataset_name, type, connection, table, schema, catalog=None):
        """
        Create a new SQL table dataset in the project, and return a handle to interact with it.

        :param str dataset_name: the name of the dataset to create. Must not already exist
        :param str type: the type of the dataset
        :param str connection: the name of the connection
        :param str table: the name of the table in the connection
        :param str schema: the schema of the table
        :param str catalog: [optional] the catalog of the table

        :returns: A dataset handle
        :rtype: :class:`dataikuapi.dss.dataset.DSSDataset`
        """
        obj = {
            "name": dataset_name,
            "projectKey": self.project_key,
            "type": type,
            "params": {
                "connection": connection,
                "mode": "table",
                "table": table,
                "schema": schema,
                "catalog": catalog
            }
        }
        self.client._perform_json("POST", "/projects/%s/datasets/" % self.project_key,
                                  body=obj)
        return DSSDataset(self.client, self.project_key, dataset_name)

    def new_managed_dataset_creation_helper(self, dataset_name):
        """
        .. caution::
            Deprecated. Please use :meth:`new_managed_dataset`
        """
        warnings.warn("new_managed_dataset_creation_helper is deprecated, please use new_managed_dataset",
                      DeprecationWarning)
        return DSSManagedDatasetCreationHelper(self, dataset_name)

    def new_managed_dataset(self, dataset_name):
        """
        Initializes the creation of a new managed dataset. Returns a
        :class:`dataikuapi.dss.dataset.DSSManagedDatasetCreationHelper` or one of its subclasses to complete
        the creation of the managed dataset.

        Usage example:

        .. code-block:: python

            builder = project.new_managed_dataset("my_dataset")
            builder.with_store_into("target_connection")
            dataset = builder.create()

        :param str dataset_name: Name of the dataset to create

        :returns: An object to create the managed dataset
        :rtype: :class:`dataikuapi.dss.dataset.DSSManagedDatasetCreationHelper`
        """
        return DSSManagedDatasetCreationHelper(self, dataset_name)

    ################
    # Labeling tasks
    ################
    def get_labeling_task(self, labeling_task_id):
        """
        Get a handle to interact with a specific labeling task

        :param str labeling_task_id: the id of the desired labeling task

        :returns: A labeling task handle
        :rtype: :class:`dataikuapi.dss.labeling_task.DSSLabelingTask`
        """
        return DSSLabelingTask(self.client, self.project_key, labeling_task_id)

    ########################################################
    # Streaming endpoints
    ########################################################

    def list_streaming_endpoints(self, as_type="listitems"):
        """
        List the streaming endpoints in this project.

        :param str as_type: How to return the list. Supported values are "listitems" and "objects"
            (defaults to **listitems**).
        :returns: The list of the streaming endpoints. If "as_type" is "listitems", each one as a
            :class:`dataikuapi.dss.streaming_endpoint.DSSStreamingEndpointListItem`. If "as_type" is "objects",
            each one as a :class:`dataikuapi.dss.streaming_endpoint.DSSStreamingEndpoint`
        :rtype: list
        """
        items = self.client._perform_json("GET", "/projects/%s/streamingendpoints/" % self.project_key)
        if as_type == "listitems" or as_type == "listitem":
            return [DSSStreamingEndpointListItem(self.client, item) for item in items]
        elif as_type == "objects" or as_type == "object":
            return [DSSStreamingEndpoint(self.client, self.project_key, item["id"]) for item in items]
        else:
            raise ValueError("Unknown as_type")

    def get_streaming_endpoint(self, streaming_endpoint_name):
        """
        Get a handle to interact with a specific streaming endpoint

        :param str streaming_endpoint_name: the name of the desired streaming endpoint

        :returns: A streaming endpoint handle
        :rtype: :class:`dataikuapi.dss.streaming_endpoint.DSSStreamingEndpoint`
        """
        return DSSStreamingEndpoint(self.client, self.project_key, streaming_endpoint_name)

    def create_streaming_endpoint(self, streaming_endpoint_name, type, params=None):
        """
        Create a new streaming endpoint in the project, and return a handle to interact with it.

        The precise structure of **params** depends on the specific streaming endpoint
        type. To know which fields exist for a given streaming endpoint type,
        create a streaming endpoint from the UI, and use :meth:`get_streaming_endpoint` to retrieve the configuration
        of the streaming endpoint and inspect it. Then reproduce a similar structure in the
        :meth:`create_streaming_endpoint` call.

        Not all settings of a streaming endpoint can be set at creation time (for example partitioning). After creation,
        you'll have the ability to modify the streaming endpoint.

        :param str streaming_endpoint_name: the name for the new streaming endpoint
        :param str type: the type of the streaming endpoint
        :param dict params: the parameters for the type, as a python dict (defaults to **{}**)

        :returns: A streaming endpoint handle
        :rtype: :class:`dataikuapi.dss.streaming_endpoint.DSSStreamingEndpoint`
        """
        if params is None:
            params = {}
        obj = {
            "id": streaming_endpoint_name,
            "projectKey": self.project_key,
            "type": type,
            "params": params
        }
        self.client._perform_json("POST", "/projects/%s/streamingendpoints/" % self.project_key,
                                  body=obj)
        return DSSStreamingEndpoint(self.client, self.project_key, streaming_endpoint_name)

    def create_kafka_streaming_endpoint(self, streaming_endpoint_name, connection=None, topic=None):
        """
        Create a new kafka streaming endpoint in the project, and return a handle to interact with it.

        :param str streaming_endpoint_name: the name for the new streaming endpoint
        :param str connection: the name of the kafka connection (defaults to **None**)
        :param str topic: the name of the kafka topic (defaults to **None**)

        :returns: A streaming endpoint handle
        :rtype: :class:`dataikuapi.dss.streaming_endpoint.DSSStreamingEndpoint`
        """
        obj = {
            "id": streaming_endpoint_name,
            "projectKey": self.project_key,
            "type": "kafka",
            "params": {}
        }
        if connection is not None:
            obj["params"]["connection"] = connection
        if topic is not None:
            obj["params"]["topic"] = topic
        self.client._perform_json("POST", "/projects/%s/streamingendpoints/" % self.project_key,
                                  body=obj)
        return DSSStreamingEndpoint(self.client, self.project_key, streaming_endpoint_name)

    def create_httpsse_streaming_endpoint(self, streaming_endpoint_name, url=None):
        """
        Create a new https streaming endpoint in the project, and return a handle to interact with it.

        :param str streaming_endpoint_name: the name for the new streaming endpoint
        :param str url: the url of the endpoint (defaults to **None**)

        :returns: A streaming endpoint handle
        :rtype: :class:`dataikuapi.dss.streaming_endpoint.DSSStreamingEndpoint`
        """
        obj = {
            "id": streaming_endpoint_name,
            "projectKey": self.project_key,
            "type": "httpsse",
            "params": {}
        }
        if url is not None:
            obj["params"]["url"] = url
        self.client._perform_json("POST", "/projects/%s/streamingendpoints/" % self.project_key,
                                  body=obj)
        return DSSStreamingEndpoint(self.client, self.project_key, streaming_endpoint_name)

    def new_managed_streaming_endpoint(self, streaming_endpoint_name, streaming_endpoint_type=None):
        """
        Initializes the creation of a new streaming endpoint. Returns a
        :class:`dataikuapi.dss.streaming_endpoint.DSSManagedStreamingEndpointCreationHelper`
        to complete the creation of the streaming endpoint

        :param str streaming_endpoint_name: Name of the new streaming endpoint - must be unique in the project
        :param str streaming_endpoint_type: Type of the new streaming endpoint (optional if it can be inferred from a
            connection type)

        :returns: An object to create the streaming endpoint
        :rtype: :class:`~dataikuapi.dss.streaming_endpoint.DSSManagedStreamingEndpointCreationHelper`
        """
        return DSSManagedStreamingEndpointCreationHelper(self, streaming_endpoint_name, streaming_endpoint_type)

    ########################################################
    # Lab and ML
    # Don't forget to synchronize with DSSDataset.*
    ########################################################

    def create_prediction_ml_task(self, input_dataset, target_variable,
                                  ml_backend_type="PY_MEMORY",
                                  guess_policy="DEFAULT",
                                  prediction_type=None,
                                  wait_guess_complete=True):

        """Creates a new prediction task in a new visual analysis lab
        for a dataset.

        :param str input_dataset: the dataset to use for training/testing the model
        :param str target_variable: the variable to predict
        :param str ml_backend_type: ML backend to use, one of PY_MEMORY, MLLIB or H2O (defaults to **PY_MEMORY**)
        :param str guess_policy: Policy to use for setting the default parameters.  Valid values are: DEFAULT,
            SIMPLE_FORMULA, DECISION_TREE, EXPLANATORY and PERFORMANCE (defaults to **DEFAULT**)
        :param str prediction_type: The type of prediction problem this is. If not provided the prediction type will be
            guessed. Valid values are: BINARY_CLASSIFICATION, REGRESSION, MULTICLASS (defaults to **None**)
        :param boolean wait_guess_complete: if False, the returned ML task will be in 'guessing' state, i.e. analyzing
            the input dataset to determine feature handling and algorithms (defaults to **True**). You should wait for
            the guessing to be completed by calling **wait_guess_complete** on the returned object before doing anything
            else (in particular calling **train** or **get_settings**)

        :returns: A ML task handle of type 'PREDICTION'
        :rtype: :class:`dataikuapi.dss.ml.DSSMLTask`
        """
        obj = {
            "inputDataset": input_dataset,
            "taskType": "PREDICTION",
            "targetVariable": target_variable,
            "backendType": ml_backend_type,
            "guessPolicy": guess_policy
        }

        if prediction_type is not None:
            obj["predictionType"] = prediction_type

        ref = self.client._perform_json("POST", "/projects/%s/models/lab/" % self.project_key, body=obj)
        ret = DSSMLTask(self.client, self.project_key, ref["analysisId"], ref["mlTaskId"])

        if wait_guess_complete:
            ret.wait_guess_complete()
        return ret

    def create_clustering_ml_task(self, input_dataset,
                                  ml_backend_type="PY_MEMORY",
                                  guess_policy="KMEANS",
                                  wait_guess_complete=True):

        """Creates a new clustering task in a new visual analysis lab for a dataset.

        The returned ML task will be in 'guessing' state, i.e. analyzing
        the input dataset to determine feature handling and algorithms.

        You should wait for the guessing to be completed by calling
        **wait_guess_complete** on the returned object before doing anything
        else (in particular calling **train** or **get_settings**)

        :param str ml_backend_type: ML backend to use, one of PY_MEMORY, MLLIB or H2O (defaults to **PY_MEMORY**)
        :param str guess_policy: Policy to use for setting the default parameters.  Valid values are: KMEANS and
            ANOMALY_DETECTION (defaults to **KMEANS**)
        :param boolean wait_guess_complete: if False, the returned ML task will be in 'guessing' state, i.e. analyzing
            the input dataset to determine feature handling and algorithms (defaults to **True**). You should wait for
            the guessing to be completed by calling **wait_guess_complete** on the returned object before doing anything
            else (in particular calling **train** or **get_settings**)

        :returns: A ML task handle of type 'CLUSTERING'
        :rtype: :class:`dataikuapi.dss.ml.DSSMLTask`
        """

        obj = {
            "inputDataset": input_dataset,
            "taskType": "CLUSTERING",
            "backendType": ml_backend_type,
            "guessPolicy": guess_policy
        }

        ref = self.client._perform_json("POST", "/projects/%s/models/lab/" % self.project_key, body=obj)
        mltask = DSSMLTask(self.client, self.project_key, ref["analysisId"], ref["mlTaskId"])

        if wait_guess_complete:
            mltask.wait_guess_complete()
        return mltask

    def create_timeseries_forecasting_ml_task(self, input_dataset, target_variable,
                                              time_variable,
                                              timeseries_identifiers=None,
                                              guess_policy="TIMESERIES_DEFAULT",
                                              wait_guess_complete=True):
        """Creates a new time series forecasting task in a new visual analysis lab for a dataset.

        :param string input_dataset: The dataset to use for training/testing the model
        :param string target_variable: The variable to forecast
        :param string time_variable:  Column to be used as time variable. Should be a Date (parsed) column.
        :param list timeseries_identifiers:  List of columns to be used as time series identifiers (when the dataset has multiple series)
        :param string guess_policy: Policy to use for setting the default parameters.
                                    Valid values are: TIMESERIES_DEFAULT, TIMESERIES_STATISTICAL, and TIMESERIES_DEEP_LEARNING
        :param boolean wait_guess_complete: If False, the returned ML task will be in 'guessing' state, i.e. analyzing the input dataset to determine feature handling and algorithms.
                                            You should wait for the guessing to be completed by calling
                                            ``wait_guess_complete`` on the returned object before doing anything
                                            else (in particular calling ``train`` or ``get_settings``)
        :return: :class:`dataiku.dss.ml.DSSMLTask`
        """
        obj = {
            "inputDataset": input_dataset,
            "taskType": "PREDICTION",
            "targetVariable": target_variable,
            "timeVariable": time_variable,
            "timeseriesIdentifiers": timeseries_identifiers,
            "backendType": "PY_MEMORY",
            "guessPolicy":  guess_policy,
            "predictionType": "TIMESERIES_FORECAST"
        }

        ref = self.client._perform_json(
            "POST",
            "/projects/{project_key}/models/lab/".format(project_key=self.project_key),
            body=obj
        )
        ret = DSSMLTask(self.client, self.project_key, ref["analysisId"], ref["mlTaskId"])

        if wait_guess_complete:
            ret.wait_guess_complete()
        return ret

    def create_multi_target_prediction_ml_task(self, input_dataset,
                                               target_variables,
                                               guess_policy="MULTI_TARGET_DEFAULT",
                                               wait_guess_complete=True):
        """Creates a new multi-target regression task in a new visual analysis lab for a dataset.

        :param string input_dataset: The dataset to use for training/testing the model
        :param list target_variables: List of target variables to predict
        :param string guess_policy: Policy to use for setting the default parameters.
                                    Valid values are: MULTI_TARGET_DEFAULT
        :param boolean wait_guess_complete: If False, the returned ML task will be in 'guessing' state, i.e. analyzing the input dataset to determine feature handling and algorithms.
                                            You should wait for the guessing to be completed by calling
                                            ``wait_guess_complete`` on the returned object before doing anything
                                            else (in particular calling ``train`` or ``get_settings``)
        :return: :class:`dataiku.dss.ml.DSSMLTask`
        """
        obj = {
            "inputDataset": input_dataset,
            "taskType": "PREDICTION",
            "targetVariables": target_variables,
            "backendType": "PY_MEMORY",
            "guessPolicy": guess_policy,
            "predictionType": "MULTI_TARGET_REGRESSION"
        }

        ref = self.client._perform_json(
            "POST",
            "/projects/{project_key}/models/lab/".format(project_key=self.project_key),
            body=obj
        )
        ret = DSSMLTask(self.client, self.project_key, ref["analysisId"], ref["mlTaskId"])

        if wait_guess_complete:
            ret.wait_guess_complete()
        return ret

    def create_causal_prediction_ml_task(self, input_dataset, outcome_variable,
                                              treatment_variable,
                                              prediction_type=None,
                                              wait_guess_complete=True):
        """Creates a new causal prediction task in a new visual analysis lab for a dataset.

        :param string input_dataset: The dataset to use for training/testing the model
        :param string outcome_variable: The outcome to predict.
        :param string treatment_variable:  Column to be used as treatment variable.
        :param string or None prediction_type: Valid values are: "CAUSAL_BINARY_CLASSIFICATION", "CAUSAL_REGRESSION" or None (in this case prediction_type will be set by the Guesser)
        :param boolean wait_guess_complete: If False, the returned ML task will be in 'guessing' state, i.e. analyzing the input dataset to determine feature handling and algorithms.
                                            You should wait for the guessing to be completed by calling
                                            ``wait_guess_complete`` on the returned object before doing anything
                                            else (in particular calling ``train`` or ``get_settings``)
        :return: :class:`dataiku.dss.ml.DSSMLTask`
        """
        obj = {
            "inputDataset": input_dataset,
            "taskType": "PREDICTION",
            "targetVariable": outcome_variable,
            "treatmentVariable": treatment_variable,
            "backendType": "PY_MEMORY",
            "guessPolicy":  "CAUSAL_PREDICTION",
            "predictionType": prediction_type  # If None, predictionType will be set by the Guesser
        }

        ref = self.client._perform_json(
            "POST",
            "/projects/{project_key}/models/lab/".format(project_key=self.project_key),
            body=obj
        )
        ret = DSSMLTask(self.client, self.project_key, ref["analysisId"], ref["mlTaskId"])

        if wait_guess_complete:
            ret.wait_guess_complete()
        return ret

    def list_ml_tasks(self):
        """
        List the ML tasks in this project

        :returns: the list of the ML tasks summaries, each one as a python dict
        :rtype: list
        """
        return self.client._perform_json("GET", "/projects/%s/models/lab/" % self.project_key)

    def get_ml_task(self, analysis_id, mltask_id):
        """
        Get a handle to interact with a specific ML task

        :param str analysis_id: the identifier of the visual analysis containing the desired ML task
        :param str mltask_id: the identifier of the desired ML task

        :returns: A ML task handle
        :rtype: :class:`dataikuapi.dss.ml.DSSMLTask`
        """
        return DSSMLTask(self.client, self.project_key, analysis_id, mltask_id)

    def list_mltask_queues(self):
        """
        List non-empty ML task queues in this project

        :returns: an iterable listing of MLTask queues (each a dict)
        :rtype: :class:`dataikuapi.dss.ml.DSSMLTaskQueues`
        """
        data = self.client._perform_json("GET", "/projects/%s/models/labs/mltask-queues" % self.project_key)
        return DSSMLTaskQueues(data)

    def create_analysis(self, input_dataset):
        """
        Creates a new visual analysis lab for a dataset.

        :param str input_dataset: the dataset to use for the analysis

        :returns: A visual analysis handle
        :rtype: :class:`dataikuapi.dss.analysis.DSSAnalysis`
        """

        obj = {
            "inputDataset": input_dataset
        }

        ref = self.client._perform_json("POST", "/projects/%s/lab/" % self.project_key, body=obj)
        return DSSAnalysis(self.client, self.project_key, ref["id"])

    def list_analyses(self):
        """
        List the visual analyses in this project

        :returns: the list of the visual analyses summaries, each one as a python dict
        :rtype: list
        """
        return self.client._perform_json("GET", "/projects/%s/lab/" % self.project_key)

    def get_analysis(self, analysis_id):
        """
        Get a handle to interact with a specific visual analysis

        :param str analysis_id: the identifier of the desired visual analysis

        :returns: A visual analysis handle
        :rtype: :class:`dataikuapi.dss.analysis.DSSAnalysis`
        """
        return DSSAnalysis(self.client, self.project_key, analysis_id)

    ########################################################
    # Saved models
    ########################################################

    def list_saved_models(self, include_shared=False):
        """
        List the saved models in this project

        :param boolean include_shared: If **True**, also lists the saved models from other projects that are shared in this project (defaults to **False**).
        :returns: the list of the saved models, each one as a python dict
        :rtype: list[DSSSavedModel]
        """
        return self.client._perform_json(
            "GET", "/projects/%s/savedmodels/" % self.project_key,
            params={"foreign": include_shared})

    def get_saved_model(self, sm_id):
        """
        Get a handle to interact with a specific saved model

        :param str sm_id: the identifier of the desired saved model

        :returns: A saved model handle
        :rtype: :class:`dataikuapi.dss.savedmodel.DSSSavedModel`
        """
        return DSSSavedModel(self.client, self.project_key, sm_id)

    def create_mlflow_pyfunc_model(self, name, prediction_type=None):
        """
        Creates a new external saved model for storing and managing MLFlow models

        :param str name: Human readable name for the new saved model in the flow
        :param str prediction_type: Optional (but needed for most operations). One of BINARY_CLASSIFICATION, MULTICLASS,
            REGRESSION or None. Defaults to None, standing for other prediction types.
            If the Saved Model has a None prediction type, scoring, inclusion in a bundle or in an API service will be possible,
            but features related to performance analysis and explainability will not be available.

        :returns: The created saved model handle
        :rtype: :class:`dataikuapi.dss.savedmodel.DSSSavedModel`
        """
        model = {
            "savedModelType": "MLFLOW_PYFUNC",
            "predictionType": prediction_type,
            "name": name
        }

        id = self.client._perform_json("POST", "/projects/%s/savedmodels/" % self.project_key, body=model)["id"]
        return self.get_saved_model(id)

    def create_finetuned_llm_saved_model(self, name):
        """
        Creates a new finetuned LLM Saved Model for finetuning using Python code

        :param str name: Human-readable name for the new saved model in the flow

        :returns: The created saved model handle
        :rtype: :class:`dataikuapi.dss.savedmodel.DSSSavedModel`
        """
        model = {
            "savedModelType": "LLM_GENERIC",
            "name": name
        }

        id = self.client._perform_json("POST", "/projects/%s/savedmodels/" % self.project_key, body=model)["id"]
        return self.get_saved_model(id)

    def create_external_model(self, name, prediction_type, configuration):
        """
        Creates a new Saved model that can contain external remote endpoints as versions.

        :param string name: Human-readable name for the new saved model in the flow
        :param string prediction_type: One of BINARY_CLASSIFICATION, MULTICLASS or REGRESSION
        :param dict configuration: A dictionary containing the desired external saved model configuration.

          - For SageMaker, the syntax is:

            .. code-block:: python

                configuration = {
                    "protocol": "sagemaker",
                    "region": "<region-name>"
                    "connection": "<connection-name>"
                }

            Where the parameters have the following meaning:

            - ``region``: The AWS region of the endpoint, e.g. ``eu-west-1``
            - ``connection``: (optional) The DSS SageMaker connection to use for authentication. If not defined,
              credentials will be derived from environment. See the reference documentation for details.

          - For Databricks, the syntax is:

            .. code-block:: python

                configuration = {
                    "protocol": "databricks",
                    "connection": "<connection-name>"
                }

          - For AzureML, syntax is:

            .. code-block:: python

                configuration = {
                    "protocol": "azure-ml",
                    "connection": "<connection-name>",
                    "subscription_id": "<id>",
                    "resource_group": "<rg>",
                    "workspace": "<workspace>"
                }

            Where the parameters have the following meaning:

            - ``connection``: (optional) The DSS Azure ML connection to use for authentication. If not defined,
              credentials will be derived from environment. See the reference documentation for details.
            - ``subscription_id``: The Azure subscription ID
            - ``resource_group``: The Azure resource group
            - ``workspace``: The Azure ML workspace

          - For Vertex AI, syntax is:

            .. code-block:: python

                configuration = {
                    "protocol": "vertex-ai",
                    "region": "<region-name>"
                    "connection": "<connection-name>",
                    "project_id": "<name> or <id>"
                }

            Where the parameters have the following meaning:

            - ``region``: The GCP region of the endpoint, e.g. ``europe-west-1``
            - ``connection``: (optional) The DSS Vertex AI connection to use for authentication. If not defined,
              credentials will be derived from environment. See the reference documentation for details.
            - ``project_id``: The ID or name of the GCP project

        - Example: create a saved model for SageMaker endpoints serving binary classification models in region eu-west-1

          .. code-block:: python

            import dataiku
            client = dataiku.api_client()
            project = client.get_default_project()
            configuration = {
                "protocol": "sagemaker",
                "region": "eu-west-1"
            }
            sm = project.create_external_model("SaveMaker Proxy Model", "BINARY_CLASSIFICATION", configuration)

        - Example: create a saved model for Vertex AI endpoints serving regression models in region eu-west-1, on
          project "my-project", performing authentication using DSS connection "vertex_conn" of type "Vertex AI".

          .. code-block:: python

            import dataiku
            client = dataiku.api_client()
            project = client.get_default_project()
            configuration = {
                "protocol": "vertex-ai",
                "region": "europe-west1",
                "connection": "vertex_conn"
                "project_id": "my-project"
            }
            sm = project.create_external_model("Vertex AI Proxy Model", "BINARY_CLASSIFICATION", configuration)

        """
        model = {
            "savedModelType": "PROXY_MODEL",
            "predictionType": prediction_type,
            "name": name,
            "proxyModelConfiguration": configuration
        }

        saved_model_id = self.client._perform_json("POST", "/projects/%s/savedmodels/" % self.project_key, body=model)["id"]
        return self.get_saved_model(saved_model_id)

    ########################################################
    # Managed folders
    ########################################################

    def list_managed_folders(self):
        """
        List the managed folders in this project

        :returns: the list of the managed folders, each one as a python dict
        :rtype: list
        """
        return self.client._perform_json(
            "GET", "/projects/%s/managedfolders/" % self.project_key)

    def get_managed_folder(self, odb_id):
        """
        Get a handle to interact with a specific managed folder

        :param str odb_id: the identifier of the desired managed folder

        :returns: A managed folder handle
        :rtype: :class:`dataikuapi.dss.managedfolder.DSSManagedFolder`
        """
        return DSSManagedFolder(self.client, self.project_key, odb_id)

    def create_managed_folder(self, name, folder_type=None, connection_name="filesystem_folders"):
        """
        Create a new managed folder in the project, and return a handle to interact with it

        :param str name: the name of the managed folder
        :param str folder_type: type of storage (defaults to **None**). Supported built-in values include
            ``Filesystem``, ``HDFS``, ``S3``, ``GCS``, ``FTP``, ``SFTP``, ``SCP``, ``SharePointOnline``,
            ``Azure`` and ``DatabricksVolume``.
        :param str connection_name: the connection name (defaults to **filesystem_folders**)

        :returns: A managed folder handle
        :rtype: :class:`dataikuapi.dss.managedfolder.DSSManagedFolder`
        """
        obj = {
            "name": name,
            "projectKey": self.project_key,
            "type": folder_type,
            "params": {
                "connection": connection_name,
                "path": "/${projectKey}/${odbId}"
            }
        }
        res = self.client._perform_json("POST", "/projects/%s/managedfolders/" % self.project_key,
                                        body=obj)
        odb_id = res['id']
        return DSSManagedFolder(self.client, self.project_key, odb_id)

    ########################################################
    # Model evaluation stores
    ########################################################

    def _fetch_evaluation_stores(self, flavor):
        url = "/projects/%s/evaluationstores/" % self.project_key
        return self.client._perform_json("GET", url, params={"flavor": flavor})

    def list_model_evaluation_stores(self):
        """
        List the model evaluation stores in this project.

        :returns: The list of the model evaluation stores
        :rtype: list of :class:`dataikuapi.dss.modelevaluationstore.DSSModelEvaluationStore`
        """
        items = self._fetch_evaluation_stores(flavor=None)
        ret = []
        for item in items:
            flavor = item.get("mesFlavor")
            if flavor == "TABULAR":
                ret.append(DSSModelEvaluationStore(self.client, self.project_key, item["id"]))
            else:
                ret.append(DSSEvaluationStore(self.client, self.project_key, item["id"]))
        return ret

    def list_evaluation_stores(self, flavor=None):
        """
        List the evaluation stores in this project.

        :param str flavor: either "TABULAR", "LLM" or "AGENT"  (optional). If specified, will only return evaluation
            stores of that flavor. If not, will return evaluation stores of flavors "TABULAR" and "LLM"

        :returns: The list of the model evaluation stores
        :rtype: list of :class:`dataikuapi.dss.evaluationstore.DSSEvaluationStore`
        """
        items = self._fetch_evaluation_stores(flavor=flavor)
        return [DSSEvaluationStore(self.client, self.project_key, item["id"]) for item in items]

    def get_model_evaluation_store(self, mes_id):
        """
        Get a handle to interact with a specific model evaluation store

        :param str mes_id: the id of the desired model evaluation store

        :returns: A model evaluation store handle
        :rtype: :class:`dataikuapi.dss.modelevaluationstore.DSSModelEvaluationStore`
        """
        return DSSModelEvaluationStore(self.client, self.project_key, mes_id)

    def get_evaluation_store(self, evaluation_store_id):
        """
        Get a handle to interact with a specific evaluation store

        :param str evaluation_store_id: the id of the desired evaluation store

        :returns: A model evaluation store handle
        :rtype: :class:`dataikuapi.dss.evaluationstore.DSSEvaluationStore`
        """
        return DSSEvaluationStore(self.client, self.project_key, evaluation_store_id)

    def _create_evaluation_store(self, name, flavor):
        obj = {"projectKey": self.project_key, "name": name}
        return self.client._perform_json(
            "POST", "/projects/%s/evaluationstores/" % self.project_key, params={"flavor": flavor}, body=obj
        )

    def create_model_evaluation_store(self, name):
        """
        Create a new model evaluation store in the project, and return a handle to interact with it.

        :param str name: the name for the new model evaluation store

        :returns: A model evaluation store handle
        :rtype: :class:`dataikuapi.dss.modelevaluationstore.DSSModelEvaluationStore`
        """
        res = self._create_evaluation_store(name, flavor="TABULAR")
        return DSSModelEvaluationStore(self.client, self.project_key, res["id"])

    def create_evaluation_store(self, name, flavor):
        """
        Create a new evaluation store in the project, and return a handle to interact with it.

        :param str name: the name for the new model evaluation store
        :param str flavor: the flavor of evaluation store that should be created. Either "TABULAR", "AGENT", or "LLM"

        :returns: An evaluation store handle
        :rtype: :class:`dataikuapi.dss.evaluationstore.DSSEvaluationStore`
        """
        res = self._create_evaluation_store(name, flavor=flavor)
        return DSSModelEvaluationStore(self.client, self.project_key, res["id"])

    ########################################################
    # Model comparisons
    ########################################################

    def _fetch_evaluation_comparisons(self, model_task_types):
        url = "/projects/%s/evaluationcomparisons/" % self.project_key
        return self.client._perform_json("GET", url, params={"modelTaskTypes": model_task_types})

    def list_model_comparisons(self):
        """
        List the model comparisons in this project.

        :returns: The list of the model comparisons
        :rtype: list
        """
        items = self._fetch_evaluation_comparisons(model_task_types=None)

        ret = []
        for item in items:
            model_task_type = item.get("modelTaskType", item.get("predictionType"))
            if model_task_type == "LLM":
                ret.append(DSSEvaluationComparison(self.client, self.project_key, item["id"]))
            else:
                ret.append(DSSModelComparison(self.client, self.project_key, item["id"]))
        return ret

    def list_evaluation_comparisons(self, model_task_types=None):
        """
        List the evaluation comparisons in this project.

        :param list[str] model_task_types: (optional) a list comprised of one or more of the following:
            "BINARY_CLASSIFICATION", "REGRESSION", "MULTICLASS", "TIMESERIES_FORECASTING",
            "CAUSAL_BINARY_CLASSIFICATION", "CAUSAL_REGRESSION", "LLM", "AGENT". If specified, will only return
            evaluation comparisons of the given types. If not, will return comparisons of types
            "BINARY_CLASSIFICATION", "REGRESSION", "MULTICLASS", "TIMESERIES_FORECASTING",
            "CAUSAL_BINARY_CLASSIFICATION", "CAUSAL_REGRESSION" and "LLM"

        :returns: The list of the evaluation comparisons
        :rtype: list
        """
        items = self._fetch_evaluation_comparisons(model_task_types=model_task_types)
        return [DSSEvaluationComparison(self.client, self.project_key, item["id"]) for item in items]

    def get_model_comparison(self, mec_id):
        """
        Get a handle to interact with a specific model comparison

        :param str mec_id: the id of the desired model comparison

        :returns: A model comparison handle
        :rtype: :class:`dataikuapi.dss.modelcomparison.DSSModelComparison`
        """
        return DSSModelComparison(self.client, self.project_key, mec_id)

    def get_evaluation_comparison(self, comparison_id):
        """
        Get a handle to interact with a specific evaluation comparison

        :param str comparison_id: the id of the desired evaluation comparison

        :returns: A model comparison handle
        :rtype: :class:`dataikuapi.dss.evaluationcomparison.DSSEvaluationComparison`
        """
        return DSSEvaluationComparison(self.client, self.project_key, comparison_id)

    def create_model_comparison(self, name, prediction_type):
        """
        Create a new model comparison in the project, and return a handle to interact with it.

        :param str name: the name for the new model comparison
        :param str prediction_type: one of BINARY_CLASSIFICATION, REGRESSION, MULTICLASS, TIMESERIES_FORECAST,
                                    CAUSAL_BINARY_CLASSIFICATION, CAUSAL_REGRESSION

        :returns: A new model comparison handle
        :rtype: :class:`dataikuapi.dss.modelcomparison.DSSModelComparison`
        """
        obj = {"projectKey": self.project_key, "displayName": name, "predictionType": prediction_type}
        res = self.client._perform_json("POST", "/projects/%s/modelcomparisons/" % self.project_key, body=obj)
        mec_id = res["id"]
        return DSSModelComparison(self.client, self.project_key, mec_id)

    def create_evaluation_comparison(self, name, model_task_type):
        """
        Create a new evaluation comparison in the project, and return a handle to interact with it.

        :param str name: the name for the new model comparison
        :param str model_task_type: one of BINARY_CLASSIFICATION, REGRESSION, MULTICLASS, TIMESERIES_FORECAST,
                                    CAUSAL_BINARY_CLASSIFICATION, CAUSAL_REGRESSION, LLM, AGENT

        :returns: A new evaluation comparison handle
        :rtype: :class:`dataikuapi.dss.evaluation.DSSEvaluationComparison`
        """
        obj = {"projectKey": self.project_key, "displayName": name, "predictionType": model_task_type}
        res = self.client._perform_json("POST", "/projects/%s/evaluationcomparisons/" % self.project_key, body=obj)
        mec_id = res['id']
        return DSSEvaluationComparison(self.client, self.project_key, mec_id)

    ########################################################
    # Jobs
    ########################################################

    def list_jobs(self, as_type="listitems"):
        """
        List the jobs in this project

        :param str as_type: How to return the list. Supported values are "listitems" and "objects" (defaults to **listitems**).
        :returns: The list of jobs. If "as_type" is "listitems", each item is a
            :class:`dataikuapi.dss.job.DSSJobListItem`. If "as_type" is "objects", each item is a
            :class:`dataikuapi.dss.job.DSSJob`.
        :rtype: list
        """
        items = self.client._perform_json(
            "GET", "/projects/%s/jobs/" % self.project_key)
        if as_type == "listitems" or as_type == "listitem":
            return [DSSJobListItem(self.client, item) for item in items]
        elif as_type == "objects" or as_type == "object":
            return [DSSJobListItem(self.client, item).to_job() for item in items]
        else:
            raise ValueError("Unknown as_type")

    def list_running_jobs(self, as_type="listitems"):
        """
        List the currently-running jobs in this project.

        :param str as_type: How to return the list. Supported values are "listitems" and "objects" (defaults to **listitems**).
        :returns: The list of running jobs. If "as_type" is "listitems", each item is a
            :class:`dataikuapi.dss.job.DSSJobListItem`. If "as_type" is "objects", each item is a
            :class:`dataikuapi.dss.job.DSSJob`.
        :rtype: list
        """
        items = self.client._perform_json("GET", "/projects/%s/jobs/running/" % self.project_key)
        if as_type == "listitems" or as_type == "listitem":
            return [DSSJobListItem(self.client, item) for item in items]
        elif as_type == "objects" or as_type == "object":
            return [DSSJobListItem(self.client, item).to_job() for item in items]
        else:
            raise ValueError("Unknown as_type")

    def get_job(self, id):
        """
        Get a handler to interact with a specific job

        :param str id: the id of the desired job

        :returns: A job handle
        :rtype: :class:`dataikuapi.dss.job.DSSJob`
        """
        return DSSJob(self.client, self.project_key, id)

    def start_job(self, definition):
        """
        Create a new job, and return a handle to interact with it

        :param dict definition: The definition should contain:

            * the type of job (RECURSIVE_BUILD, NON_RECURSIVE_FORCED_BUILD, RECURSIVE_FORCED_BUILD,\
                RECURSIVE_MISSING_ONLY_BUILD)
            * a list of outputs to build from the available types: (DATASET, MANAGED_FOLDER, SAVED_MODEL,\
                STREAMING_ENDPOINT, KNOWLEDGE_BANK)
            * (Optional) a refreshHiveMetastore field (True or False) to specify whether to re-synchronize the Hive\
                metastore for recomputed HDFS datasets.
            * (Optional) a autoUpdateSchemaBeforeEachRecipeRun field (True or False) to specify whether to auto update\
                the schema before each recipe run.

        :returns: A job handle
        :rtype: :class:`dataikuapi.dss.job.DSSJob`
        """
        job_def = self.client._perform_json("POST", "/projects/%s/jobs/" % self.project_key, body=definition)
        return DSSJob(self.client, self.project_key, job_def['id'])

    def start_job_and_wait(self, definition, no_fail=False):
        """
        Starts a new job and waits for it to complete.

        :param dict definition: The definition should contain:

            * the type of job (RECURSIVE_BUILD, NON_RECURSIVE_FORCED_BUILD, RECURSIVE_FORCED_BUILD,\
                RECURSIVE_MISSING_ONLY_BUILD)
            * a list of outputs to build from the available types: (DATASET, MANAGED_FOLDER, SAVED_MODEL,\
                STREAMING_ENDPOINT, KNOWLEDGE_BANK)
            * (Optional) a refreshHiveMetastore field (True or False) to specify whether to re-synchronize the Hive\
                metastore for recomputed HDFS datasets.
            * (Optional) a autoUpdateSchemaBeforeEachRecipeRun field (True or False) to specify whether to auto update\
                the schema before each recipe run.

        :param bool no_fail: if true, the function won't fail even if the job fails or aborts (defaults to **False**)

        :returns: the final status of the job
        :rtype: str
        """
        job_def = self.client._perform_json("POST", "/projects/%s/jobs/" % self.project_key, body=definition)
        job = DSSJob(self.client, self.project_key, job_def['id'])
        waiter = DSSJobWaiter(job)
        return waiter.wait(no_fail)

    def new_job(self, job_type='NON_RECURSIVE_FORCED_BUILD'):
        """
        Create a job to be run.
        You need to add outputs to the job (i.e. what you want to build) before running it.

        .. code-block:: python

            job_builder = project.new_job()
            job_builder.with_output("mydataset")
            complete_job = job_builder.start_and_wait()
            print("Job %s done" % complete_job.id)

        :param str job_type: the type of job (RECURSIVE_BUILD, NON_RECURSIVE_FORCED_BUILD, RECURSIVE_FORCED_BUILD,
            RECURSIVE_MISSING_ONLY_BUILD) (defaults to `NON_RECURSIVE_FORCED_BUILD`)

        :returns: A job handle
        :rtype: :class:`dataikuapi.dss.project.JobDefinitionBuilder`
        """
        return JobDefinitionBuilder(self, job_type)

    def new_job_definition_builder(self, job_type='NON_RECURSIVE_FORCED_BUILD'):
        """
        .. caution::
            Deprecated. Please use :meth:`new_job`
        """
        warnings.warn("new_job_definition_builder is deprecated, please use new_job", DeprecationWarning)
        return JobDefinitionBuilder(self, job_type)

    ########################################################
    # Jupyter Notebooks
    ########################################################

    def list_jupyter_notebooks(self, active=False, as_type="object"):
        """
        List the jupyter notebooks of a project.

        :param bool active: if True, only return currently running jupyter notebooks (defaults to **active**).
        :param string as_type: How to return the list. Supported values are "listitems" and "object" (defaults to
            **object**).

        :returns: The list of the notebooks. If "as_type" is "listitems", each one as a
            :class:`dataikuapi.dss.jupyternotebook.DSSJupyterNotebookListItem`, if "as_type" is "objects", each one as a
            :class:`dataikuapi.dss.jupyternotebook.DSSJupyterNotebook`
        :rtype: list of :class:`dataikuapi.dss.jupyternotebook.DSSJupyterNotebookListItem` or list of
            :class:`dataikuapi.dss.jupyternotebook.DSSJupyterNotebook`
        """
        notebook_items = self.client._perform_json("GET", "/projects/%s/jupyter-notebooks/" % self.project_key,
                                                   params={"active": active})
        if as_type == "listitems" or as_type == "listitem":
            return [DSSJupyterNotebookListItem(self.client, notebook_item) for notebook_item in notebook_items]
        elif as_type == "objects" or as_type == "object":
            return [DSSJupyterNotebook(self.client, self.project_key, notebook_item["name"]) for notebook_item in
                    notebook_items]
        else:
            raise ValueError("Unknown as_type")

    def get_jupyter_notebook(self, notebook_name):
        """
        Get a handle to interact with a specific jupyter notebook

        :param str notebook_name: The name of the jupyter notebook to retrieve

        :returns: A handle to interact with this jupyter notebook
        :rtype: :class:`dataikuapi.dss.jupyternotebook.DSSJupyterNotebook` jupyter notebook handle
        """
        return DSSJupyterNotebook(self.client, self.project_key, notebook_name)

    def create_jupyter_notebook(self, notebook_name, notebook_content):
        """
        Create a new jupyter notebook and get a handle to interact with it

        :param str notebook_name: the name of the notebook to create
        :param dict notebook_content: the data of the notebook to create, as a dict.
            The data will be converted to a JSON string internally.
            Use :meth:`DSSJupyterNotebook.get_content()` on a similar existing **DSSJupyterNotebook** object in order
            to get a sample definition object.
        :returns: A handle to interact with the newly created jupyter notebook
        :rtype: dataikuapi.dss.jupyternotebook.DSSJupyterNotebook
        """
        self.client._perform_json("POST", "/projects/%s/jupyter-notebooks/%s" % (self.project_key, notebook_name),
                                  body=notebook_content)
        return self.get_jupyter_notebook(notebook_name)

    ########################################################
    # SQL Notebooks
    ########################################################

    def list_sql_notebooks(self, as_type="listitems"):
        """
        List the SQL notebooks of a project

        :param string as_type: How to return the list. Supported values are "listitems" and "objects" (defaults to
            **listitems**)

        :returns: The list of the notebooks. If "as_type" is "listitems", each one as a
            :class:`dataikuapi.dss.sqlnotebook.DSSSQLNotebookListItem`, if "as_type" is "objects", each one as a
            :class:`dataikuapi.dss.sqlnotebook.DSSSQLNotebook`
        :rtype: List of :class:`dataikuapi.dss.sqlnotebook.DSSSQLNotebookListItem` or list of
            :class:`dataikuapi.dss.sqlnotebook.DSSSQLNotebook`
        """
        notebook_items = self.client._perform_json("GET", "/projects/%s/sql-notebooks/" % self.project_key)
        if as_type == "listitems" or as_type == "listitem":
            return [DSSSQLNotebookListItem(self.client, notebook_item) for notebook_item in notebook_items]
        elif as_type == "objects" or as_type == "object":
            return [DSSSQLNotebook(self.client, self.project_key, notebook_item["id"])
                    for notebook_item in notebook_items]
        else:
            raise ValueError("Unknown as_type")

    def get_sql_notebook(self, notebook_id):
        """
        Get a handle to interact with a specific SQL notebook

        :param string notebook_id: The id of the SQL notebook to retrieve

        :returns: A handle to interact with this SQL notebook
        :rtype: :class:`dataikuapi.dss.sqlnotebook.DSSSQLNotebook` SQL notebook handle
        """
        return DSSSQLNotebook(self.client, self.project_key, notebook_id)

    def create_sql_notebook(self, notebook_content):
        """
        Create a new SQL notebook and get a handle to interact with it

        :param dict notebook_content: The data of the notebook to create, as a dict. The data will be converted to a
            JSON string internally. Use :meth:`DSSSQLNotebook.get_content()` on a similar existing **DSSSQLNotebook**
            object in order to get a sample definition object
        :returns: A handle to interact with the newly created SQL notebook
        :rtype: :class:`dataikuapi.dss.sqlnotebook.DSSSQLNotebook` SQL notebook handle
        """
        notebook = self.client._perform_json("POST", "/projects/%s/sql-notebooks/" % self.project_key,
                                             body=notebook_content)
        return DSSSQLNotebook(self.client, self.project_key, notebook["id"])

    ########################################################
    # Continuous activities
    ########################################################

    def list_continuous_activities(self, as_objects=True):
        """
        List the continuous activities in this project

        :param bool as_objects: if True, returns a list of
            :class:`dataikuapi.dss.continuousactivity.DSSContinuousActivity` objects, else returns a list of python
            dicts (defaults to **True**)

        :returns: a list of the continuous activities, each one as a python dict, containing both the definition and
            the state
        :rtype: list
        """
        list = self.client._perform_json("GET", "/projects/%s/continuous-activities/" % self.project_key)
        if as_objects:
            return [DSSContinuousActivity(self.client, a['projectKey'], a['recipeId']) for a in list]
        else:
            return list

    def get_continuous_activity(self, recipe_id):
        """
        Get a handler to interact with a specific continuous activities

        :param str recipe_id: the identifier of the recipe controlled by the continuous activity

        :returns: A job handle
        :rtype: :class:`dataikuapi.dss.continuousactivity.DSSContinuousActivity`
        """
        return DSSContinuousActivity(self.client, self.project_key, recipe_id)

    ########################################################
    # Variables
    ########################################################

    def get_variables(self):
        """
        Gets the variables of this project.

        :returns: a dictionary containing two dictionaries : "standard" and "local".
                  "standard" are regular variables, exported with bundles.
                  "local" variables are not part of the bundles for this project
        :rtype: dict
        """
        return self.client._perform_json(
            "GET", "/projects/%s/variables/" % self.project_key)

    def set_variables(self, obj):
        """
        Sets the variables of this project.

        .. warning::
            If executed from a python recipe, the changes made by `set_variables` will not be "seen" in that recipe.
            Use the internal API dataiku.get_custom_variables() instead if this behavior is needed

        :param dict obj: must be a modified version of the object returned by get_variables
        """
        if not "standard" in obj:
            raise ValueError("Missing 'standard' key in argument")
        if not "local" in obj:
            raise ValueError("Missing 'local' key in argument")

        self.client._perform_empty(
            "PUT", "/projects/%s/variables/" % self.project_key, body=obj)

    def update_variables(self, variables, type="standard"):
        """
        Updates a set of variables for this project

        :param variables dict: a dict of variable name -> value to set. Keys of the dict must be strings.
                    Values in the dict can be strings, numbers, booleans, lists or dicts
        :param type str: Can be "standard" to update regular variables or "local" to update local-only
                    variables that are not part of bundles for this project (defaults to **standard**)
        """

        current_variables = self.get_variables()
        current_variables[type].update(variables)
        self.set_variables(current_variables)

    @property
    def document_extractor(self):
        """

        :returns: A handle to interact with a DSS-managed Document Extractor
        :rtype: :class:`dataikuapi.dss.document_extractor.DocumentExtractor`
        """
        return DocumentExtractor(self.client, self.project_key)

    ########################################################
    # Document templating
    ########################################################

    def render_document_template(self, template_type, data,
                                 template_str=None, template_bytes=None, template_ref=None,
                                 output_format=None, output_ref=None):
        """
        Render a document template

        :param str template_type: One of "CEL_EXPANSION", "JINJA", "DOCX_JINJA".
        :param dict data: Variables to substitute in the template.
        :param str template_str: Template content as string, supported by CEL_EXPANSION and JINJA.
        :param bytes template_bytes: Template as bytes, supported by DOCX_JINJA.
        :param DocumentRef template_ref: Input template document, a managed folder file or inline content.
        :param str output_format: Output format, one of "PDF", "DOCX", "TEXT".
        :param DocumentRef output_ref: Output document to write to, e.g. a managed folder file. When unspecified, return output inline.
        :returns: The rendered document
        :rtype: :class:`dataikuapi.dss.project.DocumentTemplateRenderingResponse`
        """
        valid_types = ["CEL_EXPANSION", "JINJA", "DOCX_JINJA"]
        if template_type not in valid_types:
            raise ValueError("Invalid template_type, it must be one of %s" % valid_types)
        if template_type == "DOCX_JINJA":
            if template_bytes is None and template_ref is None:
                raise ValueError("Either template_bytes or template_ref is required for DOCX_JINJA")
        else:
            if template_str is None and template_ref is None:
                raise ValueError("Either template_str or template_ref is required for %s" % template_type)

        valid_output_formats = ["PDF", "DOCX", "TEXT"]
        if output_format not in valid_output_formats:
            raise ValueError("Invalid output_format, it must be one of %s" % valid_output_formats)

        payload = {
            "templateType": template_type,
            "data": data,
            "outputFormat": output_format
        }
        if template_ref is None:
            if template_str is not None:
                template_ref = InlineDocumentRef(template_str, InlineDocumentRef.CONTENT_TYPE_PLAIN_TEXT)
            elif template_bytes is not None:
                template_ref = InlineDocumentRef(base64.b64encode(template_bytes).decode("utf-8"), InlineDocumentRef.CONTENT_TYPE_BASE64_BYTES)
            else:
                raise ValueError("No template found, one of template_str, template_bytes or template_ref must be set")
        if template_ref is not None:
            if not isinstance(template_ref, DocumentRef):
                raise ValueError("Unsupported template document ref type %s, document templating only supports DocumentRef objects", template_ref.type)
            payload["templateRef"] = template_ref.as_dict()

        if output_ref is None:
            output_ref = InlineDocumentRef("", InlineDocumentRef.CONTENT_TYPE_PLAIN_TEXT)
        if not isinstance(output_ref, DocumentRef):
            raise ValueError("Unsupported output document ref type %s, document templating only supports DocumentRef objects", template_ref.type)
        payload["destinationRef"] = output_ref.as_dict()

        ret = self.client._perform_json(
            "POST",
            "/projects/%s/document-templating/actions/render-template" % self.project_key,
            body=payload)
        return DocumentTemplateRenderingResponse(self.client, self.project_key, ret)

    ########################################################
    # API Services
    ########################################################

    def list_api_services(self, as_type="listitems"):
        """
        List the API services in this project

        :param str as_type: How to return the list. Supported values are "listitems" and "objects" (defaults to **listitems**).

        :returns: The list of the datasets. If "as_type" is "listitems",
            each one as a :class:`dataikuapi.dss.apiservice.DSSAPIServiceListItem`. If "as_type" is "objects",
            each one as a :class:`dataikuapi.dss.apiservice.DSSAPIService`
        :rtype: list
        """
        items = self.client._perform_json("GET", "/projects/%s/apiservices/" % self.project_key)
        if as_type == "listitems" or as_type == "listitem":
            return [DSSAPIServiceListItem(self.client, item) for item in items]
        elif as_type == "objects" or as_type == "object":
            return [DSSAPIService(self.client, self.project_key, item["id"]) for item in items]
        else:
            raise ValueError("Unknown as_type")

    def create_api_service(self, service_id):
        """
        Create a new API service, and returns a handle to interact with it. The newly-created
        service does not have any endpoint.

        :param str service_id: the ID of the API service to create
        :returns: A API Service handle
        :rtype: :class:`dataikuapi.dss.apiservice.DSSAPIService`
        """
        self.client._perform_empty("POST", "/projects/%s/apiservices/%s" % (self.project_key, service_id))
        return DSSAPIService(self.client, self.project_key, service_id)

    def get_api_service(self, service_id):
        """
        Get a handle to interact with a specific API Service from the API Designer

        :param str service_id: The identifier of the API Designer API Service to retrieve
        :returns: A handle to interact with this API Service
        :rtype: :class:`dataikuapi.dss.apiservice.DSSAPIService`
        """
        return DSSAPIService(self.client, self.project_key, service_id)

    ########################################################
    # Bundles / Export and Publish (Design node)
    ########################################################

    def list_exported_bundles(self):
        """
        List all the bundles created in this project on the Design Node.

        :returns: A dictionary of all bundles for a project on the Design node.
        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s/bundles/exported" % self.project_key)

    def export_bundle(self, bundle_id, release_notes=None, evaluate_project_standards_checks=True):
        """
        Creates a new project bundle on the Design node

        :param str bundle_id: bundle id tag
        :param str release_notes: important changes introduced in the bundle
        :param evaluate_project_standards_checks: indicates whether the Project Standards Checks applyting to this project should be run
        """
        return self.client._perform_json(
            method="PUT",
            path="/projects/%s/bundles/exported/%s" % (self.project_key, bundle_id),
            params={"releaseNotes": release_notes, "evaluateProjectStandardsChecks": evaluate_project_standards_checks}
        )

    def delete_exported_bundle(self, bundle_id):
        """
        Deletes a project bundle from the Design node
        :param str bundle_id: bundle id tag
        """
        return self.client._perform_json("DELETE", "/projects/%s/bundles/exported/%s" % (self.project_key, bundle_id))

    def get_exported_bundle_archive_stream(self, bundle_id):
        """
        Download a bundle archive that can be deployed in a DSS automation Node, as a binary stream.

        .. warning::

            The stream must be closed after use. Use a **with** statement to handle closing the stream at the end of
            the block by default. For example:

            .. code-block:: python

                    with project.get_exported_bundle_archive_stream('v1') as fp:
                        # use fp

                    # or explicitly close the stream after use
                    fp = project.get_exported_bundle_archive_stream('v1')
                    # use fp, then close
                    fp.close()

        :param str bundle_id: the identifier of the bundle

        """
        return self.client._perform_raw("GET",
                                        "/projects/%s/bundles/exported/%s/archive" % (self.project_key, bundle_id))

    def download_exported_bundle_archive_to_file(self, bundle_id, path):
        """
        Download a bundle archive that can be deployed in a DSS automation Node into the given output file.

        :param str bundle_id: the identifier of the bundle
        :param str path: if "-", will write to /dev/stdout
        """
        if path == "-":
            path = "/dev/stdout"
        stream = self.get_exported_bundle_archive_stream(bundle_id)

        with open(path, 'wb') as f:
            for chunk in stream.iter_content(chunk_size=10000):
                if chunk:
                    f.write(chunk)
                    f.flush()
        stream.close()

    def publish_bundle(self, bundle_id, published_project_key=None):
        """
        Publish a bundle on the Project Deployer.

        :param str bundle_id: The identifier of the bundle
        :param str published_project_key: The key of the project on the Project Deployer where the bundle will be
            published.A new published project will be created if none matches the key.
            If the parameter is not set, the key from the current :class:`DSSProject` is used.

        :returns: a dict with info on the bundle state once published. It contains the keys "publishedOn" for the
            publish date, "publishedBy" for the user who published the bundle, and "publishedProjectKey" for the key of
            the Project Deployer project used.
        :rtype: dict
        """
        params = None
        if published_project_key is not None:
            params = {"publishedProjectKey": published_project_key}
        return self.client._perform_json("POST", "/projects/%s/bundles/%s/publish" % (self.project_key, bundle_id),
                                         params=params)

    ########################################################
    # Bundles / Import (Automation node)
    ########################################################

    def list_imported_bundles(self):
        """
        List all the bundles imported for this project, on the Automation node.

        :returns: a dict containing bundle imports for a project, on the Automation node.
        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s/bundles/imported" % self.project_key)

    def import_bundle_from_archive(self, archive_path):
        """
        Imports a bundle from a zip archive path on the Automation node.

        :param str archive_path: A full path to a zip archive, for example `/home/dataiku/my-bundle-v1.zip`
        """
        return self.client._perform_json("POST",
                                         "/projects/%s/bundles/imported/actions/importFromArchive" % (self.project_key),
                                         params={"archivePath": osp.abspath(archive_path)})

    def import_bundle_from_stream(self, fp):
        """
        Imports a bundle from a file stream, on the Automation node.

        Usage example:

        .. code-block:: python

            project = client.get_project('MY_PROJECT')
            with open('/home/dataiku/my-bundle-v1.zip', 'rb') as f:
                project.import_bundle_from_stream(f)

        :param file-like fp: file handler.
        """
        files = {'file': fp}
        return self.client._perform_empty("POST",
                                          "/projects/%s/bundles/imported/actions/importFromStream" % (self.project_key),
                                          files=files)

    def activate_bundle(self, bundle_id, scenarios_to_enable=None):
        """
        Activates a bundle in this project.

        :param str bundle_id: The ID of the bundle to activate
        :param dict scenarios_to_enable: An optional dict of scenarios to enable or disable upon bundle activation. The
               format of the dict should be scenario IDs as keys with values of True or False (defaults to **{}**).
        :returns: A report containing any error or warning messages that occurred during bundle activation
        :rtype: dict
        """
        options = {"scenariosActiveOnActivation": scenarios_to_enable} if scenarios_to_enable else {}

        return self.client._perform_json("POST",
                                         "/projects/%s/bundles/imported/%s/actions/activate" % (
                                         self.project_key, bundle_id), body=options)

    def preload_bundle(self, bundle_id):
        """
        Preloads a bundle that has been imported on the Automation node

        :param str bundle_id: the bundle_id for an existing imported bundle
        """
        return self.client._perform_json("POST",
                                         "/projects/%s/bundles/imported/%s/actions/preload" % (
                                         self.project_key, bundle_id))

    def delete_imported_bundle(self, bundle_id):
        """
        Deletes a bundle that has been imported on the Automation node

        :param str bundle_id: The identifier of the bundle
        """
        return self.client._perform_json("DELETE", "/projects/%s/bundles/imported/%s" % (self.project_key, bundle_id))

    ########################################################
    # Testing with DSS test scenarios report
    ########################################################

    def get_last_test_scenario_runs_report(self, bundle_id=None):
        """
        Download a report describing the outcome of the latest test scenario runs performed in this project.
        On an Automation node, you can specify a bundle id, otherwise the report concerns the active bundle.

        Usage example:

        .. code-block:: python

            project = client.get_project('MY_PROJECT')
            with open('/tmp/report.xml', 'wb') as f:
                f.write(project.get_last_test_scenario_runs_report().content)

        :param str (optional) bundle_id: bundle id tag

        :returns: the HTTP response to read the report content from, in a JUnit XML format
        :rtype: :class:`requests.models.Response`
        """
        return self.client._perform_raw(
            "GET",
            "/projects/%s/scenarios/last-test-scenario-runs-report" % self.project_key,
            params={"bundleId": bundle_id}
        )

    def get_last_test_scenario_runs_html_report(self, bundle_id=None):
        """
        Download a report describing the outcome of the latest test scenario runs performed in this project.
        On an Automation node, you can specify a bundle id, otherwise the report concerns the active bundle.

        :param str (optional) bundle_id: bundle id tag

        Usage example:

        .. code-block:: python

            project = client.get_project('MY_PROJECT')
            with open('/tmp/report.html', 'wb') as f:
                f.write(project.get_last_test_scenario_runs_html_report().content)

        :returns: the HTTP response to read the report content from, in an HTML format
        :rtype: :class:`requests.models.Response`
        """
        return self.client._perform_raw(
            "GET",
            "/projects/%s/scenarios/last-test-scenario-runs-html-report" % self.project_key,
            params={"bundleId": bundle_id}
        )

    ########################################################
    # Scenarios
    ########################################################

    def list_scenarios(self, as_type="listitems"):
        """
        List the scenarios in this project.

        :param str as_type: How to return the list. Supported values are "listitems" and "objects"
            (defaults to **listitems**).
        :returns: The list of the datasets. If "rtype" is "listitems", each one as a
            :class:`dataikuapi.dss.scenario.DSSScenarioListItem`.
            If "rtype" is "objects", each one as a :class:`dataikuapi.dss.scenario.DSSScenario`
        :rtype: list
        """
        items = self.client._perform_json("GET", "/projects/%s/scenarios/" % self.project_key)
        if as_type == "listitems":
            return [DSSScenarioListItem(self.client, item) for item in items]
        elif as_type == "objects":
            return [DSSScenario(self.client, self.project_key, item["id"]) for item in items]
        else:
            raise ValueError("Unknown as_type")

    def get_scenario(self, scenario_id):
        """
        Get a handle to interact with a specific scenario

        :param str: scenario_id: the ID of the desired scenario

        :returns: A scenario handle
        :rtype: :class:`dataikuapi.dss.scenario.DSSScenario`
        """
        return DSSScenario(self.client, self.project_key, scenario_id)

    def create_scenario(self, scenario_name, type, definition=None):
        """
        Create a new scenario in the project, and return a handle to interact with it

        :param str scenario_name: The name for the new scenario. This does not need to be unique
                                (although this is strongly recommended)
        :param str type: The type of the scenario. MUst be one of 'step_based' or 'custom_python'
        :param dict definition: the JSON definition of the scenario. Use **get_definition(with_status=False)** on an
                existing **DSSScenario** object in order to get a sample definition object
                (defaults to **{'params': {}}**)

        :returns: a :class:`dataikuapi.dss.scenario.DSSScenario` handle to interact with the newly-created scenario
        """
        if definition is None:
            definition = {'params': {}}
        definition['type'] = type
        definition['name'] = scenario_name
        scenario_id = self.client._perform_json("POST", "/projects/%s/scenarios/" % self.project_key,
                                                body=definition)['id']
        return DSSScenario(self.client, self.project_key, scenario_id)


    ########################################################
    # Recipes
    ########################################################

    def list_recipes(self, as_type="listitems"):
        """
        List the recipes in this project

        :param str as_type: How to return the list. Supported values are "listitems" and "objects"
            (defaults to **listitems**).
        :returns: The list of the recipes. If "as_type" is "listitems", each one as a
            :class:`dataikuapi.dss.recipe.DSSRecipeListItem`. If "as_type" is "objects", each one as a
            :class:`dataikuapi.dss.recipe.DSSRecipe`
        :rtype: list
        """
        items = self.client._perform_json("GET", "/projects/%s/recipes/" % self.project_key)
        if as_type == "listitems" or as_type == "listitem":
            return [DSSRecipeListItem(self.client, item) for item in items]
        elif as_type == "objects" or as_type == "object":
            return [DSSRecipe(self.client, self.project_key, item["name"]) for item in items]
        else:
            raise ValueError("Unknown as_type")

    def get_recipe(self, recipe_name):
        """
        Gets a :class:`dataikuapi.dss.recipe.DSSRecipe` handle to interact with a recipe

        :param str recipe_name: The name of the recipe

        :returns: A recipe handle
        :rtype: :class:`dataikuapi.dss.recipe.DSSRecipe`
        """
        return DSSRecipe(self.client, self.project_key, recipe_name)

    def create_recipe(self, recipe_proto, creation_settings):
        """
        Create a new recipe in the project, and return a handle to interact with it.
        We strongly recommend that you use the creator helpers instead of calling this directly.

        Some recipe types require additional parameters in creation_settings:

        * 'grouping' : a 'groupKey' column name
        * 'python', 'sql_query', 'hive', 'impala' : the code of the recipe as a 'payload' string

        :param dict recipe_proto: a prototype for the recipe object. Must contain at least 'type' and 'name'
        :param dict creation_settings: recipe-specific creation settings

        :returns: A recipe handle
        :rtype: :class:`dataikuapi.dss.recipe.DSSRecipe`
        """
        recipe_proto["projectKey"] = self.project_key
        definition = {'recipePrototype': recipe_proto, 'creationSettings': creation_settings}
        recipe_name = self.client._perform_json("POST", "/projects/%s/recipes/" % self.project_key,
                                                body=definition)['name']
        return DSSRecipe(self.client, self.project_key, recipe_name)

    def new_recipe(self, type, name=None):
        """
        Initializes the creation of a new recipe. Returns a :class:`dataikuapi.dss.recipe.DSSRecipeCreator`
        or one of its subclasses to complete the creation of the recipe.

        .. warning::
            Only works with native recipes, use `create_recipe` for custom recipes.

        Usage example:

        .. code-block:: python

            grouping_recipe_builder = project.new_recipe("grouping")
            grouping_recipe_builder.with_input("dataset_to_group_on")
            # Create a new managed dataset for the output in the "filesystem_managed" connection
            grouping_recipe_builder.with_new_output("grouped_dataset", "filesystem_managed")
            grouping_recipe_builder.with_group_key("column")
            recipe = grouping_recipe_builder.build()

            # After the recipe is created, you can edit its settings
            recipe_settings = recipe.get_settings()
            recipe_settings.set_column_aggregations("value", sum=True)
            recipe_settings.save()

            # And you may need to apply new schemas to the outputs
            recipe.compute_schema_updates().apply()

        :param str type: Type of the recipe
        :param str name: Optional, base name for the new recipe.
        :returns: A new DSS Recipe Creator handle
        :rtype: :class:`dataikuapi.dss.recipe.DSSRecipeCreator`
        """

        if type == "generate_features":
            return recipe.GenerateFeaturesRecipeCreator(name, self)
        elif type == "grouping":
            return recipe.GroupingRecipeCreator(name, self)
        elif type == "upsert":
            return recipe.UpsertRecipeCreator(name, self)
        elif type == "window":
            return recipe.WindowRecipeCreator(name, self)
        elif type == "sync":
            return recipe.SyncRecipeCreator(name, self)
        elif type == "csync":
            return recipe.ContinuousSyncRecipeCreator(name, self)
        elif type == "pivot":
            return recipe.PivotRecipeCreator(name, self)
        elif type == "sort":
            return recipe.SortRecipeCreator(name, self)
        elif type == "topn":
            return recipe.TopNRecipeCreator(name, self)
        elif type == "distinct":
            return recipe.DistinctRecipeCreator(name, self)
        elif type == "join":
            return recipe.JoinRecipeCreator(name, self)
        elif type == "vstack":
            return recipe.StackRecipeCreator(name, self)
        elif type == "sampling":
            return recipe.SamplingRecipeCreator(name, self)
        elif type == "split":
            return recipe.SplitRecipeCreator(name, self)
        elif type == "prepare" or type == "shaker":
            return recipe.PrepareRecipeCreator(name, self)
        elif type == "prediction_scoring":
            return recipe.PredictionScoringRecipeCreator(name, self)
        elif type == "evaluation":
            return recipe.EvaluationRecipeCreator(name, self)
        elif type == "standalone_evaluation":
            return recipe.StandaloneEvaluationRecipeCreator(name, self)
        elif type == "nlp_llm_evaluation":
            return recipe.LLMEvaluationRecipeCreator(name, self)
        elif type == "nlp_agent_evaluation":
            return recipe.AgentEvaluationRecipeCreator(name, self)
        elif type == "clustering_scoring":
            return recipe.ClusteringScoringRecipeCreator(name, self)
        elif type == "download":
            return recipe.DownloadRecipeCreator(name, self)
        elif type == 'export':
            return recipe.ExportRecipeCreator(name, self)
        elif type == "sql_query":
            return recipe.SQLQueryRecipeCreator(name, self)
        elif type in ["python", "r", "sql_script", "pyspark", "sparkr", "spark_scala", "shell", "spark_sql_query"]:
            return recipe.CodeRecipeCreator(name, type, self)
        elif type in ["cpython", "ksql", "streaming_spark_scala"]:
            return recipe.CodeRecipeCreator(name, type, self)
        elif type == "extract_failed_rows":
            return recipe.ExtractFailedRowsRecipeCreator(name, self)
        elif type == "nlp_llm_rag_embedding" or type == "embed_dataset":
            return recipe.EmbedDatasetRecipeCreator(name, self)
        elif type == "embed_documents":
            return recipe.EmbedDocumentsRecipeCreator(name, self)
        elif type == "extract_content":
            return recipe.ExtractContentRecipeCreator(name, self)
        elif type == "extract_fields":
            return recipe.ExtractFieldsRecipeCreator(name, self)
        elif type == "prompt":
            return recipe.PromptRecipeCreator(name, self)
        else:
            raise ValueError("Unknown type. Please use create_recipe for custom recipes")


    ########################################################
    # Flow
    ########################################################

    def get_flow(self):
        """
        :returns: A Flow handle
        :rtype: A :class:`dataikuapi.dss.flow.DSSProjectFlow`
        """
        return DSSProjectFlow(self.client, self)

    ########################################################
    # Security
    ########################################################

    def sync_datasets_acls(self):
        """
        Resync permissions on HDFS datasets in this project

        .. attention::
            This call requires an API key with admin rights

        :returns: a handle to the task of resynchronizing the permissions
        :rtype: :class:`dataikuapi.dss.future.DSSFuture`

        """
        future_response = self.client._perform_json(
            "POST", "/projects/%s/actions/sync" % (self.project_key))
        return DSSFuture(self.client, future_response.get('jobId', None), future_response)

    ########################################################
    # Notebooks
    ########################################################

    def list_running_notebooks(self, as_objects=True):
        """
        .. caution::
            Deprecated. Use :meth:`DSSProject.list_jupyter_notebooks`

        List the currently-running notebooks

        :returns: list of notebooks. Each object contains at least a 'name' field
        :rtype: list
        """
        notebook_list = self.client._perform_json("GET", "/projects/%s/notebooks/active" % self.project_key)
        if as_objects:
            return [DSSNotebook(self.client, notebook['projectKey'], notebook['name'], notebook) for notebook in
                    notebook_list]
        else:
            return notebook_list

    ########################################################
    # Tags
    ########################################################

    def get_tags(self):
        """
        List the tags of this project.

        :returns: a dictionary containing the tags with a color
        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s/tags" % self.project_key)

    def set_tags(self, tags=None):
        """
        Set the tags of this project.
        :param dict tags: must be a modified version of the object returned by list_tags (defaults to **{}**)
        """
        if tags is None:
            tags = {}
        return self.client._perform_empty("PUT", "/projects/%s/tags" % self.project_key, body=tags)

    ########################################################
    # Macros
    ########################################################

    def list_macros(self, as_objects=False):
        """
        List the macros accessible in this project

        :param as_objects: if True, return the macros as :class:`dataikuapi.dss.macro.DSSMacro`
                        macro handles instead of a list of python dicts (defaults to **False**)
        :returns: the list of the macros
        :rtype: list
        """
        macros = self.client._perform_json(
            "GET", "/projects/%s/runnables/" % self.project_key)
        if as_objects:
            return [DSSMacro(self.client, self.project_key, m["runnableType"], m) for m in macros]
        else:
            return macros

    def get_macro(self, runnable_type):
        """
        Get a handle to interact with a specific macro

        :param str runnable_type: the identifier of a macro
        :returns: A macro handle
        :rtype: :class:`dataikuapi.dss.macro.DSSMacro`
        """
        return DSSMacro(self.client, self.project_key, runnable_type)

    ########################################################
    # Wiki
    ########################################################
    def get_wiki(self):
        """
        Get the wiki

        :returns: the wiki associated to the project
        :rtype: :class:`dataikuapi.dss.wiki.DSSWiki`
        """
        return DSSWiki(self.client, self.project_key)

    ########################################################
    # Discussions
    ########################################################
    def get_object_discussions(self):
        """
        Get a handle to manage discussions on the project

        :returns: the handle to manage discussions
        :rtype: :class:`dataikuapi.dss.discussion.DSSObjectDiscussions`
        """
        return DSSObjectDiscussions(self.client, self.project_key, "PROJECT", self.project_key)

    ########################################################
    # Tables import
    ########################################################

    def init_tables_import(self):
        """
        Start an operation to import Hive or SQL tables as datasets into this project

        :returns: a :class:`dataikuapi.dss.project.TablesImportDefinition` to add tables to import
        :rtype: :class:`dataikuapi.dss.project.TablesImportDefinition`
        """
        return TablesImportDefinition(self.client, self.project_key)

    def list_sql_schemas(self, connection_name):
        """
        Lists schemas from which tables can be imported in a SQL connection

        :param str connection_name: name of the SQL connection

        :returns: an array of schemas names
        :rtype: list
        """
        return self._list_schemas(connection_name)

    def list_iceberg_namespaces(self, connection_name):
        """
        Lists namespaces from which tables can be imported in a Iceberg connection

        :param str connection_name: name of the Iceberg connection

        :returns: an array of namespaces
        :rtype: list
        """
        return self._list_namespaces(connection_name)

    def list_hive_databases(self):
        """
        Lists Hive databases from which tables can be imported

        :returns: an array of databases names
        :rtype: list
        """
        return self._list_schemas("@virtual(hive-jdbc):default")

    def _list_schemas(self, connection_name):
        return self.client._perform_json("GET", "/projects/%s/datasets/tables-import/actions/list-schemas" % (
            self.project_key),
                                         params={"connectionName": connection_name})

    def _list_namespaces(self, connection_name):
        return self.client._perform_json("GET", "/projects/%s/datasets/tables-import/actions/list-namespaces" % (
            self.project_key),
                                         params={"connectionName": connection_name})

    def list_sql_tables(self, connection_name, schema_name=None):
        """
        Lists tables to import in a SQL connection

        :param str connection_name: name of the SQL connection
        :param str schema_name: Optional, name of the schema in the SQL connection in which to list tables.

        :returns: an array of tables
        :rtype: list
        """
        ret = self.client._perform_json("GET",
                                        "/projects/%s/datasets/tables-import/actions/list-tables" % (self.project_key),
                                        params={"connectionName": connection_name, "schemaName": schema_name})

        def to_schema_table_pair(x):
            return {"schema": x.get("schema", None), "table": x["table"]}

        return [to_schema_table_pair(x) for x in DSSFuture.get_result_wait_if_needed(self.client, ret)['tables']]

    def list_iceberg_tables(self, connection_name, namespace=None):
        """
        Lists tables to import in a Iceberg connection

        :param str connection_name: name of the Iceberg connection
        :param str namespace: Optional, namespace in the Iceberg connection to list tables from.

        :returns: an array of tables
        :rtype: list
        """
        ret = self.client._perform_json("GET",
                                        "/projects/%s/datasets/tables-import/actions/list-tables" % (self.project_key),
                                        params={"connectionName": connection_name, "namespace": namespace})

        def to_namespace_table_pair(x):
            return {"namespace": x.get("namespace", None), "table": x["table"]}

        return [to_namespace_table_pair(x) for x in DSSFuture.get_result_wait_if_needed(self.client, ret)['tables']]

    def list_hive_tables(self, hive_database):
        """
        Lists tables to import in a Hive database

        :param str hive_database: name of the Hive database

        :returns: an array of tables
        :rtype: list
        """
        connection_name = "@virtual(hive-jdbc):" + hive_database
        ret = self.client._perform_json("GET",
                                        "/projects/%s/datasets/tables-import/actions/list-tables" % (self.project_key),
                                        params={"connectionName": connection_name})

        def to_schema_table_pair(x):
            return {"schema": x.get("databaseName", None), "table": x["table"]}

        return [to_schema_table_pair(x) for x in DSSFuture.get_result_wait_if_needed(self.client, ret)['tables']]

    def list_elasticsearch_indices_or_aliases(self, connection_name):
        ret = self.client._perform_json("GET", "/projects/%s/datasets/tables-import/actions/list-indices" % self.project_key, params={"connectionName": connection_name})
        return DSSFuture.get_result_wait_if_needed(self.client, ret)

    ########################################################
    # App designer
    ########################################################
    def get_app_manifest(self):
        """
        Gets the manifest of the application if the project is an app template or an app instance, fails otherwise.

        :returns: the manifest of the application associated to the project
        :rtype: :class:`dataikuapi.dss.app.DSSAppManifest`
        """
        raw_data = self.client._perform_json("GET", "/projects/%s/app-manifest" % self.project_key)
        return DSSAppManifest(self.client, raw_data, self.project_key)

    ########################################################
    # MLflow experiment tracking
    ########################################################
    def setup_mlflow(self, managed_folder, host=None):
        """
        Set up the dss-plugin for MLflow

        :param object managed_folder: the managed folder where MLflow artifacts should be stored. Can be either
            a managed folder id as a string, a :class:`dataikuapi.dss.managedfolder.DSSManagedFolder`, or
            a :class:`dataiku.Folder`
        :param str host: set up a custom host if the backend used is not DSS (defaults to **None**).
        """
        import mlflow
        mlflow_version = mlflow.__version__
        if mlflow_version.startswith("1.") or mlflow_version.startswith("0."):
            logger.error("MLflow < 2.0.0 (detected: {}) is unsupported and may cause compatibility issues".format(mlflow_version))
        return MLflowHandle(client=self.client, project=self, managed_folder=managed_folder, host=host)

    def get_mlflow_extension(self):
        """
        Get a handle to interact with the extension of MLflow provided by DSS

        :returns: A Mlflow Extension handle
        :rtype: :class:`dataikuapi.dss.mlflow.DSSMLflowExtension`

        """
        return DSSMLflowExtension(client=self.client, project_key=self.project_key)

    ########################################################
    # Code studios
    ########################################################
    def list_code_studios(self, as_type="listitems"):
        """
        List the code studio objects in this project

        :param str as_type: How to return the list. Supported values are "listitems" and "objects"
            (defaults to **listitems**).

        :returns: the list of the code studio objects, each one as a python dict
        :rtype: list
        """
        items = self.client._perform_json(
            "GET", "/projects/%s/code-studios/" % self.project_key)
        if as_type == "listitems" or as_type == "listitem":
            return [DSSCodeStudioObjectListItem(self.client, self.project_key, item) for item in items]
        elif as_type == "objects" or as_type == "object":
            return [DSSCodeStudioObject(self.client, self.project_key, item["id"]) for item in items]
        else:
            raise ValueError("Unknown as_type")

    def get_code_studio(self, code_studio_id):
        """
        Get a handle to interact with a specific code studio object

        :param str code_studio_id: the identifier of the desired code studio object

        :returns: A code studio object handle
        :rtype: :class:`dataikuapi.dss.codestudio.DSSCodeStudioObject`
        """
        return DSSCodeStudioObject(self.client, self.project_key, code_studio_id)

    def create_code_studio(self, name, template_id):
        """
        Create a new code studio object in the project, and return a handle to interact with it

        :param str name: the name of the code studio object
        :param str template_id: the identifier of a code studio template

        :returns: A code studio object handle
        :rtype: :class:`dataikuapi.dss.codestudio.DSSCodeStudioObject`
        """
        obj = {
            "name": name,
            "templateId": template_id
        }
        res = self.client._perform_json("POST", "/projects/%s/code-studios/" % self.project_key, body=obj)
        code_studio_id = res['codeStudio']['id']
        return DSSCodeStudioObject(self.client, self.project_key, code_studio_id)

    ########################################################
    # Project libraries
    ########################################################
    def get_library(self):
        """
        Get a handle to manage the project library

        :returns: A :class:`dataikuapi.dss.projectlibrary.DSSLibrary` handle
        :rtype: :class:`dataikuapi.dss.projectlibrary.DSSLibrary`
        """
        return DSSLibrary(self.client, self.project_key)

    ########################################################
    # LLM
    ########################################################

    def list_llms(self, purpose="GENERIC_COMPLETION", as_type="listitems"):
        """
        List the LLM usable in this project

        :param str purpose: Usage purpose of the LLM. Main values are GENERIC_COMPLETION, TEXT_EMBEDDING_EXTRACTION, IMAGE_EMBEDDING_EXTRACTION, RERANKING, IMAGE_GENERATION and DECISION
        :param str as_type: How to return the list. Supported values are "listitems" and "objects".
        :returns: The list of LLMs. If "as_type" is "listitems", each one as a :class:`dataikuapi.dss.llm.DSSLLMListItem`.
                  If "as_type" is "objects", each one as a :class:`dataikuapi.dss.llm.DSSLLM`
        :rtype: list
        """
        llms = self.client._perform_json("GET", "/projects/%s/llms?purpose=%s" % (self.project_key, purpose))
        if as_type == "listitems":
            return [DSSLLMListItem(self.client, self.project_key, item) for item in llms]
        elif as_type == "objects":
            return [DSSLLM(self.client, self.project_key, item["id"]) for item in llms]
        else:
            raise ValueError("Unknown as_type")

    def get_llm(self, llm_id):
        """
        Get a handle to interact with a specific LLM

        :param id: the identifier of an LLM
        :returns: A :class:`dataikuapi.dss.llm.DSSLLM` LLM handle
        """
        return DSSLLM(self.client, self.project_key, llm_id)

    def list_llm_usages(self):
        """
        Usages on inaccessible connections are omitted. References to deleted connections are included.

        :returns: The LLM usages in this project, including historical and trained references.
        :rtype: list[DSSLLMUsage]
        """
        items = self.client._perform_json("GET", "/projects/%s/llms/usages" % self.project_key)
        return [DSSLLMUsage(item) for item in items]

    def replace_llms(self, replacement_dict):
        """
        Replace editable LLM usages in this project.

        :param dict replacement_dict: Source LLM IDs mapped to full target LLM IDs.
            Internal LLMs (Agents, Retrieval-Augmented LLMs, fine-tuned LLMs) can be replaced by completion LLMs
            or by internal LLMs of the same type (and the same provider for fine-tuned LLMs).
            Regular LLMs cannot be replaced by internal LLMs. Targets must be available in this project.
            All editable usages are replaced. Replacements do not cascade.
        :returns: Updated objects and their count.
        :rtype: DSSLLMReplacementResult
        """
        result = self.client._perform_json("POST", "/projects/%s/llms/usages/replace" % self.project_key,
                                           body=replacement_dict)
        return DSSLLMReplacementResult(result)

    def new_llm_guardrails_query(self):
        """Create a direct guardrail query builder for this project."""
        return DSSLLMGuardrailsQuery(self.client, self.project_key)

    def list_llm_conversations(self, end_user_id=None, include_archived=False, as_type="listitems"):
        """
        List persisted LLM conversations in this project.

        :param str end_user_id: If provided, filter on this end-user ID.
        :param bool include_archived: Whether to include archived conversations.
        :param str as_type: How to return the list. Supported values are "listitems", "objects", and "dicts".
        :returns: The list of conversations.
        :rtype: list
        """
        params = {"includeArchived": include_archived}
        if end_user_id is not None:
            params["endUserId"] = end_user_id

        conversations = self.client._perform_json(
            "GET",
            "/projects/%s/conversations/" % self.project_key,
            params=params,
        )
        if as_type == "listitems":
            return [
                DSSLLMConversationListItem(self.client, self.project_key, item)
                for item in conversations
            ]
        elif as_type == "objects":
            return [
                DSSLLMConversation(
                    self.client,
                    self.project_key,
                    item["conversationId"],
                    data=item,
                )
                for item in conversations
            ]
        elif as_type == "dicts":
            return conversations
        else:
            raise ValueError("Unknown as_type")

    def get_llm_conversation(self, conversation_id):
        """
        Get a handle to interact with a specific persisted LLM conversation.

        :param str conversation_id: Identifier of the conversation.
        :returns: A :class:`dataikuapi.dss.llm.DSSLLMConversation` handle.
        :rtype: :class:`dataikuapi.dss.llm.DSSLLMConversation`
        """
        return DSSLLMConversation(
            self.client,
            self.project_key,
            conversation_id,
        ).refresh()

    def create_llm_conversation(
        self,
        conversation_id=None,
        end_user_id=None,
        llm_id=None,
        metadata=None,
        message=None,
    ):
        """
        Create a persisted LLM conversation.

        If ``message`` is omitted, return the created conversation handle. If it is
        provided, execute the first turn and return its completion response,
        with ``success`` set to ``False`` when LLM execution fails. The created
        conversation is then available through
        :attr:`dataikuapi.dss.llm.DSSLLMConversationCompletionResponse.conversation`.

        :param str conversation_id: Identifier for the conversation.
        :param str end_user_id: End-user identifier associated with the conversation.
        :param str llm_id: Default LLM identifier for the conversation. Required when ``message`` is provided.
        :param dict metadata: Metadata associated with the conversation.
        :param message: First-turn message or messages, as a string, raw
            ``user``/``system`` chat message dict, or list of those values.
        :returns: The created conversation handle, or the first persisted completion
            response when ``message`` is provided.
        :rtype: Union[:class:`dataikuapi.dss.llm.DSSLLMConversation`, :class:`dataikuapi.dss.llm.DSSLLMConversationCompletionResponse`]
        """
        if message is not None:
            if llm_id is None:
                raise ValueError(
                    "llm_id is required when creating a conversation with a first message"
                )
            return self.get_llm(llm_id).create_conversation(
                conversation_id=conversation_id,
                end_user_id=end_user_id,
                metadata=metadata,
                message=message,
            )

        return _create_llm_conversation(
            self.client,
            self.project_key,
            conversation_id=conversation_id,
            end_user_id=end_user_id,
            llm_id=llm_id,
            metadata=metadata,
        )

    ########################################################
    # Knowledge Banks
    ########################################################

    def list_knowledge_banks(self, as_type="listitems"):
        """
        List the knowledge banks of this project

        :param str as_type: How to return the list. Supported values are "listitems" and "objects".
        :returns: The list of knowledge banks. If "as_type" is "listitems", each one as a :class:`dataikuapi.dss.knowledgebank.DSSKnowledgeBankListItem`.
                  If "as_type" is "objects", each one as a :class:`dataikuapi.dss.knowledgebank.DSSKnowledgeBank`
        :rtype: list[DSSKnowledgeBank]
        """
        kbs = self.client._perform_json("GET", "/projects/%s/knowledge-banks" % (self.project_key))
        if as_type == "listitems":
            return [DSSKnowledgeBankListItem(self.client, item) for item in kbs]
        elif as_type == "objects":
            return [DSSKnowledgeBank(self.client, self.project_key, item["id"]) for item in kbs]
        else:
            raise ValueError("Unknown as_type")

    def get_knowledge_bank(self, id):
        """
        Get a handle to interact with a specific knowledge bank

        :param id: the identifier of a knowledge bank
        :returns: A :class:`dataikuapi.dss.knowledgebank.DSSKnowledgeBank` knowledge bank handle
        """
        return DSSKnowledgeBank(self.client, self.project_key, id)

    def create_knowledge_bank(self, name, vector_store_type, embedding_llm_id=None, settings=None):
        """
        Create a new knowledge bank in the project, and return a handle to interact with it

        :param str name: The name for the new knowledge bank. This does not need to be unique

        :param str vector_store_type: The vector store type to use for this knowledge bank. Valid values are:

            * CHROMA
            * PINECONE
            * ELASTICSEARCH
            * AZURE_AI_SEARCH
            * SNOWFLAKE_CORTEX_SEARCH
            * DATABRICKS_AI_SEARCH
            * VERTEX_AI_GCS_BASED
            * VERTEX_AGENT_RETRIEVAL
            * FAISS *(not recommended)*
            * QDRANT_LOCAL *(not recommended)*
            * MILVUS_LOCAL
            * MILVUS_REMOTE
            * PGVECTOR

        :param Optional[str] embedding_llm_id: The id of the embedding LLM.
            For managed KBs, must have the TEXT_EMBEDDING_EXTRACTION purpose.
            For unmanaged KBs, may be omitted when the vector store type does not require embeddings.
        :param Optional[dict] settings: Additional settings for the knowledge bank, including:

            * "managed" (bool) set to False to create an unmanaged knowledge bank
            * "connection" (str) the connection name, for remote vector stores. For ``PGVECTOR``, it should be a PostgreSQL connection.
            * "indexName" (str) the index name, for remote vector stores, including Pinecone. For ``PGVECTOR``, this is the table name.
            * "pineconeIndexName" (str) legacy alias accepted for Pinecone vector stores
            * "vectorIndexType" (str) for ``MILVUS_REMOTE`` knowledge banks, one of ``DEFAULT``, ``FLAT``, ``IVF_FLAT``, or ``HNSW``
            * "columnMapping" (dict) mappings for vector store columns, used only for unmanaged knowledge banks. Expected format:
              ``{"id": "<column name>", "vector": "<column name>", "content": "<column name>", "metadata": "<column name>"}``
              (keys depend on the selected vector store type; values are remote schema column names)
            * "metadataColumnsSchema" (list[dict]) metadata schema, where each item has format:
              ``{"name": "<column name>", "type": "<column type>"}``
              Optional per-column keys include ``"filterable"`` (bool) and ``"storageName"`` (str, physical
              column path when different from ``name``). Validation always prefers ``storageName`` when provided.
              Without ``storageName``, ``name`` is accepted only when it resolves unambiguously to a single remote
              column path.
              If a top-level column and a nested mapped metadata field share the same name, ``storageName`` is
              required.
            * "managedFolderId" (str) the id of the managed folder containing the extracted images.
                The images may be referenced by their path in the knowledge bank, and stored in this folder.

            For unmanaged knowledge banks, the caller is responsible for checking index existence and schema
            compatibility before creation.

        Example managed knowledge bank creation:

        .. code-block:: python

            kb = project.create_knowledge_bank(
                name="my_managed_kb",
                vector_store_type="CHROMA",
                embedding_llm_id="MY_EMBEDDING_LLM_ID"
            )

        Example unmanaged knowledge bank creation:

        .. code-block:: python

            settings = {
                "managed": False,
                "connection": "my_vector_store_connection",
                "indexName": "my_existing_index",
                "columnMapping": {
                    "id": "doc_id",
                    "vector": "embedding",
                    "content": "text",
                    "metadata": "metadata_json"
                },
                "metadataColumnsSchema": [
                    {"name": "source", "type": "string", "storageName": "metadata_json.source", "filterable": True},
                    {"name": "author", "type": "string", "filterable": True}
                ]
            }

            kb = project.create_knowledge_bank(
                name="my_unmanaged_kb",
                vector_store_type="ELASTICSEARCH",
                embedding_llm_id="MY_EMBEDDING_LLM_ID",
                settings=settings
            )

        :returns: a :class:`dataikuapi.dss.knowledgebank.DSSKnowledgeBank` handle to interact with the newly-created knowledge bank
        """
        settings = dict(settings or {})
        settings['name'] = name
        settings['vectorStoreType'] = vector_store_type
        if embedding_llm_id is not None:
            settings['embeddingLLMId'] = embedding_llm_id

        if "managedFolderId" in settings:
            settings["multimodalColumn"] = "DKU_MULTIMODAL_CONTENT"

        kb = self.client._perform_json("POST", "/projects/%s/knowledge-banks/" % self.project_key, body=settings)
        return DSSKnowledgeBank(self.client, self.project_key, kb["id"])

    ########################################################
    # Retrieval-Augmented LLM
    ########################################################

    def list_retrieval_augmented_llms(self, as_type="listitems"):
        """
        List the knowledge banks of this project

        :param str as_type: How to return the list. Supported values are "listitems" and "objects".
        :returns: The list of retrieval-augmented LLMs. If "as_type" is "listitems", each one as a :class:`dataikuapi.dss.retrieval_augmented_llm.DSSRetrievalAugmentedLLMListItem`.
                  If "as_type" is "objects", each one as a :class:`dataikuapi.dss.retrieval_augmented_llm.DSSRetrievalAugmentedLLM`
        :rtype: list[DSSRetrievalAugmentedLLM]
        """
        items = self.client._perform_json("GET", "/projects/%s/retrieval-augmented-llms" % (self.project_key))
        if as_type == "listitems":
            return [DSSRetrievalAugmentedLLMListItem(self.client, item) for item in items]
        elif as_type == "objects":
            return [DSSRetrievalAugmentedLLM(self.client, self.project_key, item["id"]) for item in items]
        else:
            raise ValueError("Unknown as_type")

    def get_retrieval_augmented_llm(self, id):
        """
        Get a handle to interact with a specific retrieval-augmented LLM

        :param id: the identifier of a retrieval-augmented LLM
        :returns: A :class:`dataikuapi.dss.retrieval_augmented_llm.DSSRetrievalAugmentedLLM` retrieval-augmented LLM handle
        """
        return DSSRetrievalAugmentedLLM(self.client, self.project_key, id)

    def create_retrieval_augmented_llm(self, name, knowledge_bank_ref, llm_id):
        """
        Create a new retrieval-augmented LLM in the project, and return a handle to interact with it

        :param str name: The name for the new retrieval-augmented LLM. This does not need to be unique
        :param str knowledge_bank_ref: Identifier of the Knowledge bank to use
        :param str llm_id: Identifier of the LLM to use for the RAG process

        :returns: a :class:`dataikuapi.dss.retrieval_augmented_llm.DSSRetrievalAugmentedLLM` handle to interact with the newly-created retrieval-augmented-llm
        """
        settings = {
            "name": name,
            "knowledgeBankRef": knowledge_bank_ref,
            "llmId": llm_id
        }

        ret = self.client._perform_json("POST", "/projects/%s/retrieval-augmented-llms" % self.project_key, body=settings)
        return DSSRetrievalAugmentedLLM(self.client, self.project_key, ret["id"])

    ########################################################
    # Semantic models
    ########################################################

    def list_semantic_models(self, as_type="listitems"):
        """
        List semantic models in this project.

        :param str as_type: How to return the list. Supported values are "listitems" and "objects".
        :returns: The list of semantic models. If "as_type" is "listitems", each one as a
                  :class:`dataikuapi.dss.semantic_model.DSSSemanticModelListItem`. If "as_type" is "objects",
                  each one as a :class:`dataikuapi.dss.semantic_model.DSSSemanticModel`
        :rtype: list
        """
        items = self.client._perform_json("GET", "/projects/%s/semantic-models/" % (self.project_key))
        if as_type == "listitems":
            return [DSSSemanticModelListItem(self.client, item) for item in items]
        elif as_type == "objects":
            return [DSSSemanticModel(self.client, self.project_key, item["id"]) for item in items]
        else:
            raise ValueError("Unknown as_type")

    def get_semantic_model(self, semantic_model_id):
        """
        Get a handle to interact with a specific semantic model.

        :param str semantic_model_id: identifier of a semantic model
        :returns: A :class:`dataikuapi.dss.semantic_model.DSSSemanticModel` handle
        """
        return DSSSemanticModel(self.client, self.project_key, semantic_model_id)

    def create_semantic_model(self, name):
        """
        Create a new semantic model in the project, and return a handle to interact with it.

        :param str name: The name for the new semantic model
        :returns: a :class:`dataikuapi.dss.semantic_model.DSSSemanticModel` handle
        """
        ret = self.client._perform_json(
            "POST", "/projects/%s/semantic-models/" % self.project_key, params={"name": name})
        return DSSSemanticModel(self.client, self.project_key, ret["id"])


    ########################################################
    # Agents
    ########################################################

    def list_agents(self, as_type="listitems"):
        """
        List the agents of this project

        :param str as_type: How to return the list. Supported values are "listitems" and "objects".
        :returns: The list of agents. If "as_type" is "listitems", each one as a :class:`dataikuapi.dss.agent.DSSAgentListItem`.
                  If "as_type" is "objects", each one as a :class:`dataikuapi.dss.agent.DSSAgent`
        :rtype: list[DSSAgent]
        """
        items = self.client._perform_json("GET", "/projects/%s/agents" % (self.project_key))
        if as_type == "listitems":
            return [DSSAgentListItem(self.client, item) for item in items]
        elif as_type == "objects":
            return [DSSAgent(self.client, self.project_key, item["id"]) for item in items]
        else:
            raise ValueError("Unknown as_type")

    def get_agent(self, id):
        """
        Get a handle to interact with a specific agent

        :param id: the identifier of a agent
        :returns: A :class:`dataikuapi.dss.agent.DSSAgent` agent handle
        """
        return DSSAgent(self.client, self.project_key, id)

    def create_agent(self, name, type, plugin_agent_type=None, external_agent_type=None):
        """
        Create a new agent in the project, and return a handle to interact with it

        :param str name: The name for the new agent. This does not need to be unique
        :param str type: one of PYTHON_AGENT, PLUGIN_AGENT, TOOLS_USING_AGENT, STRUCTURED_AGENT (Visual Agent) or EXTERNAL_AGENT
        :param str plugin_agent_type: only if type=PLUGIN_AGENT, the id of the custom plugin component
        :param str external_agent_type: only if type=EXTERNAL_AGENT, the external agent provider type. One of
            REMOTE_DSS_AGENT, AZURE_FOUNDRY, BEDROCK_AGENT, BEDROCK_AGENT_CORE,
            DATABRICKS_ENDPOINT, SALESFORCE_AGENTFORCE, SNOWFLAKE_AGENT or VERTEX_AI.

        :returns: a :class:`dataikuapi.dss.agent.DSSAgent` handle to interact with the newly-created agent
        """
        settings = {
            "name": name,
            "type": type,
            "pluginAgentType": plugin_agent_type,
            "externalAgentType": external_agent_type
        }

        ret = self.client._perform_json("POST", "/projects/%s/agents" % self.project_key, body=settings)
        return DSSAgent(self.client, self.project_key, ret["id"])

    def create_agent_interaction_logging_dataset(self, dataset_name, connection_id, time_partitioning=None):
        """
        Create a new agent interaction logging dataset.

        .. caution:: Deprecated. Use :meth:`create_llm_interaction_logging_dataset`

        :param dataset_name: Identifier for the dataset to create.
        :type dataset_name: str
        :param connection_id: Identifier of the connection to use (SQL or filesystem-like).
        :type connection_id: str
        :param time_partitioning: Time period of the partitioning. Can be one of "HOUR", "DAY", "MONTH". Set to None for no partitioning.
        :type time_partitioning: str | None
        """
        return self.create_llm_interaction_logging_dataset(
            dataset_name=dataset_name,
            connection_id=connection_id,
            time_partitioning=time_partitioning,
        )

    def create_llm_interaction_logging_dataset(self, dataset_name, connection_id, time_partitioning=None):
        """
        Create a new LLM interaction logging dataset.

        This dataset can be used by both agents and retrieval-augmented LLMs.

        :param dataset_name: Identifier for the dataset to create.
        :type dataset_name: str
        :param connection_id: Identifier of the connection to use (SQL or filesystem-like).
        :type connection_id: str
        :param time_partitioning: Time period of the partitioning. Can be one of "HOUR", "DAY", "MONTH". Set to None for no partitioning.
        :type time_partitioning: str | None
        """
        params = {
            "datasetName": dataset_name,
            "connectionId": connection_id,
            "timePartitioning": time_partitioning
        }
        return self.client._perform_empty(
            "POST", "/projects/%s/llm-interaction-logging-datasets" % self.project_key, params=params
        )

    ########################################################
    # Agent Tools
    ########################################################

    def new_agent_tool(self, type, name=None, id=None):
        """Initiates the creation of an agent tool. Returns a :class:`dataikuapi.dss.agent_tool.DSSAgentToolCreator`
        or one of its subclasses to complete the creation of the agent_tool

        Usage example:

        .. code-block:: python

            vector_search_tool_creator = project.new_agent_tool("VectorStoreSearch")
            vector_search_tool_creator.with_knowledge_bank("kb_id")
            vector_search_tool = vector_search_tool_creator.create()

            # After the tool is created, you can edit its settings
            tool_settings = vector_search_tool.get_settings()

            tool_settings.save()

        :param str type: Type of the agent tool to create
        :param str name: Optional, name of the new tool. Defaults to type if not specified
        :param str id: Optional, identifier of the new tool (must be unique). An id will be automatically assigned if not specified
        :rtype: :class:`dataikuapi.dss.agent_tool.DSSAgentToolCreator`
        """
        if name is None:
            name = type
        if type == "VectorStoreSearch":
            return agent_tool.DSSVectorStoreSearchAgentToolCreator(self, type, name, id)
        else:
            return DSSAgentToolCreator(self, type, name, id)

    def list_agent_tools(self, as_type="listitems", include_shared=False):
        """
        :param str as_type: How to return the list. Supported values are "listitems" and "objects" (defaults to **listitems**).
        :param boolean include_shared: If **True**, also lists the agent tools from other projects that are shared in this project (defaults to **False**).
        :returns: The list of the agent tools. If "as_type" is "listitems",
            each one as a :class:`dataikuapi.dss.dataset.DSSAgentToolListItem`. If "as_type" is "objects",
            each one as a :class:`dataikuapi.dss.dataset.DSSAgentTool`
        :rtype: list[DSSAgentToolListItem | DSSAgentTool]
        """
        ret = self.client._perform_json("GET",
                                        "/projects/%s/agents/tools?includeDescriptions=false" % (self.project_key),
                                        params={"foreign": include_shared})
        if as_type == "listitems":
            return [DSSAgentToolListItem(self.client, self.project_key, item) for item in ret["tools"]]
        elif as_type == "objects":
            return [DSSAgentTool(self.client, self.project_key, item["id"]) for item in ret["tools"]]
        else:
            raise ValueError("Unknown as_type")

    def get_agent_tool(self, tool_id):
        """
        Get a handle to interact with a specific tool

        :rtype: DSSAgentTool
        """
        return DSSAgentTool(self.client, self.project_key, tool_id)

    def list_agent_skills(self, as_type="listitems", include_shared=False):
        """
        :param str as_type: How to return the list, "listitems" or "objects".
        :param boolean include_shared: If **True**, also list the agent skills from other projects that are shared in this project (defaults to **False**).
        :returns: The list of the agent skills in this project.
        :rtype: list[DSSAgentSkillListItem | DSSAgentSkill]
        """
        ret = self.client._perform_json("GET", "/projects/%s/agents/skills" % (self.project_key), params={"foreign": include_shared})
        if as_type == "listitems":
            return [DSSAgentSkillListItem(self.client, self.project_key, item) for item in ret]
        elif as_type == "objects":
            return [
                DSSAgentSkill(self.client, item.get("projectKey", self.project_key), item["id"])
                for item in ret
            ]
        else:
            raise ValueError("Unknown as_type")

    def get_agent_skill(self, skill_id):
        """
        Get a handle to interact with a specific skill.

        :rtype: DSSAgentSkill
        """
        return DSSAgentSkill(self.client, self.project_key, skill_id)

    def get_agent_skill_loader(self, skill_refs=None):
        """
        Create a loader that exposes an explicit set of agent skills to an LLM.

        :param list[str] skill_refs: Optional local skill IDs or shared skill smart references
        :rtype: DSSAgentSkillLoader
        """
        return DSSAgentSkillLoader(self, skill_refs)

    def create_agent_skill(self, name, skill_id=None):
        """
        Create a new agent skill in the project, and return a handle to interact with it.

        :param str name: The display name for the new skill
        :param str skill_id: Optional ID for the new skill. If omitted, DSS generates a slug from the name.
        :rtype: DSSAgentSkill
        """
        params = {"name": name}
        if skill_id is not None:
            params["id"] = skill_id
        ret = self.client._perform_json(
            "POST", "/projects/%s/agents/skills" % self.project_key, params=params
        )
        return DSSAgentSkill(self.client, self.project_key, ret["id"])
    ########################################################
    # Webapps
    ########################################################

    def list_webapps(self, as_type="listitems"):
        """
        List the webapp heads of this project

        :param str as_type: How to return the list. Supported values are "listitems" and "objects".
        :returns: The list of the webapps. If "as_type" is "listitems", each one as a :class:`scenario.DSSWebAppListItem`.
                  If "as_type" is "objects", each one as a :class:`scenario.DSSWebApp`
        :rtype: list
        """
        webapps = self.client._perform_json("GET", "/projects/%s/webapps/" % self.project_key)
        if as_type == "listitems":
            return [DSSWebAppListItem(self.client, item) for item in webapps]
        elif as_type == "objects":
            return [DSSWebApp(self.client, self.project_key, item["id"]) for item in webapps]
        else:
            raise ValueError("Unknown as_type")

    def get_webapp(self, webapp_id):
        """
        Get a handle to interact with a specific webapp

        :param webapp_id: the identifier of a webapp
        :returns: A :class:`dataikuapi.dss.webapp.DSSWebApp` webapp handle
        """
        return DSSWebApp(self.client, self.project_key, webapp_id)

    def create_webapp(self, name, webapp_type="STANDARD"):
        """
        Create a new native code webapp in the project

        :param str name: the name of the webapp
        :param str webapp_type: the type of webapp to create (defaults to ``STANDARD``)
            Supported values are ``STANDARD``, ``BOKEH``, ``DASH``, ``STREAMLIT``, and ``SHINY``

        :returns: A webapp handle
        :rtype: :class:`dataikuapi.dss.webapp.DSSWebApp`
        :raises Exception: If the DSS backend returns an error.
        """
        if webapp_type not in ("STANDARD", "BOKEH", "DASH", "STREAMLIT", "SHINY"):
            raise ValueError("Webapp type not supported")
        payload = {
            "name": name,
            "type": webapp_type
        }
        webapp = self.client._perform_json("POST", "/projects/%s/webapps/" % self.project_key, body=payload)
        return DSSWebApp(self.client, self.project_key, webapp["webAppId"])


    ########################################################
    # Dashboards
    ########################################################
    def list_dashboards(self, as_type="listitems"):
        """
        List the Dashboards in this project.

        :returns: The list of the dashboards.
        :rtype: list
        """
        items = self.client._perform_json("GET", DASHBOARDS_URI_FORMAT % self.project_key)
        if as_type == "listitems":
            return [DSSDashboardListItem(self.client, item) for item in items]
        elif as_type == "objects":
            return [DSSDashboard(self.client, self.project_key, item["id"]) for item in items]
        else:
            raise ValueError("Unknown as_type")


    def get_dashboard(self, dashboard_id):
        """
        Get a handle to interact with a specific dashboard object

        :param str dashboard_id: the identifier of the desired dashboard object

        :returns: A :class:`dataikuapi.dss.dashboard.DSSDashboard` dashboard object handle
        """
        return DSSDashboard(self.client, self.project_key, dashboard_id)

    def create_dashboard(self, dashboard_name, settings=None):
        """
        Create a new dashboard in the project, and return a handle to interact with it

        :param str dashboard_name: The name for the new dashboard. This does not need to be unique
                                (although this is strongly recommended)
        :param dict settings: the JSON definition of the dashboard. Use ``get_settings()`` on an
                existing ``DSSDashboard`` object in order to get a sample settings object (defaults to `{'pages': []}`)

        :returns: a :class:`.dashboard.DSSDashboard` handle to interact with the newly-created dashboard
        """
        if settings is None:
            settings = {'pages': []}
        settings['name'] = dashboard_name
        dashboard_id = self.client._perform_json("POST", DASHBOARDS_URI_FORMAT % self.project_key,
                       body = settings)['id']
        return DSSDashboard(self.client, self.project_key, dashboard_id)

    ########################################################
    # Insights
    ########################################################
    def list_insights(self, as_type="listitems"):
        """
        List the Insights in this project.

        :returns: The list of the insights.
        :rtype: list
        """
        items = self.client._perform_json("GET", INSIGHTS_URI_FORMAT % self.project_key)
        if as_type == "listitems":
            return [DSSInsightListItem(self.client, item) for item in items]
        elif as_type == "objects":
            return [DSSInsight(self.client, self.project_key, item["id"]) for item in items]
        else:
            raise ValueError("Unknown as_type")

    def get_insight(self, insight_id):
        """
        Get a handle to interact with a specific insight object

        :param str insight_id: the identifier of the desired insight object

        :returns: A :class:`dataikuapi.dss.insight.DSSInsight` insight object handle
        """
        return DSSInsight(self.client, self.project_key, insight_id)

    def create_insight(self, creation_info):
        """
        Create a new insight in the project, and return a handle to interact with it

        :param dict creation_info: the JSON definition of the insight creation. Use ``get_settings()`` on an
                existing ``DSSInsight`` object in order to get a sample settings object

        :returns: a :class:`.insight.DSSInsight` handle to interact with the newly-created insight
        """
        insight_id = self.client._perform_json("POST", INSIGHTS_URI_FORMAT % self.project_key,
                       body = {"insightPrototype": creation_info})['id']
        return DSSInsight(self.client, self.project_key, insight_id)

    ########################################################
    # Cobuild
    ########################################################

    def new_cobuild_conversation(self):
        """
        Start a new empty Cobuild conversation.

        Cobuild is an AI assistant that can inspect and build Flows, recipes, datasets,
        dashboards, and other DSS objects.

        Example usage::

            project = client.get_project("MY_PROJECT")
            conv = project.new_cobuild_conversation()

            response = conv.send_message(
                "Update wiki article 123 to add a one-line banner",
                allow_edit_project=True,
            )
            print(response.message)

        Without the appropriate edit permission, Cobuild asks before using tools that create or
        edit objects. Pass ``allow_edit_project=True`` for project objects, or
        ``allow_edit_managed_folder_contents=["FOLDER_ID"]`` for files in specific managed
        folders. In the public API, missing permissions are returned as an error response::

            project = client.get_project("MY_PROJECT")
            conv = project.new_cobuild_conversation()

            response = conv.send_message("Update wiki article 123 to add a one-line banner")
            print(response.message)

        Cobuild can also pause and request an explicit answer before continuing::

            project = client.get_project("MY_PROJECT")
            conv = project.new_cobuild_conversation()

            response = conv.send_message("Use the best date column for sorting")
            if response.is_question_request:
                print("Question:", response.title)
                print("Choices:", response.predefined_answers)
                print("Allow custom answer:", response.allow_custom_answer)
                response = conv.answer_question(
                    answers=["OrderDate"],
                    rejected=False,
                    used_custom_answer=False
                )
                print(response.message)

        Cobuild can draft a plan before making changes. Continue sending messages with
        ``conversation_mode=CobuildConversationMode.PLAN`` while revising the draft, then
        approve it to execute the plan and return its final response. Discard an active plan
        before switching back to plan mode::

            from dataikuapi.dss.cobuild import CobuildConversationMode

            conv = project.new_cobuild_conversation()
            conv.send_message("Plan a cleanup of stale datasets", conversation_mode=CobuildConversationMode.PLAN)
            conv.approve_plan()

        :returns: a handle to the newly created empty conversation
        :rtype: :class:`dataikuapi.dss.cobuild.DSSCobuildConversation`
        """
        raw = self.client._perform_json(
            "POST",
            "/projects/%s/cobuild/conversations" % self.project_key,
            body={},
        )
        return DSSCobuildConversation(self.client, self.project_key, raw["conversationId"])

    ########################################################
    # Git
    ########################################################

    def get_project_git(self):
        """
        Gets an handle to perform operations on the project's git repository.

        :returns: a handle to perform git operations on project.
        :rtype: :class:`dataikuapi.dss.project.DSSProjectGit`
        """
        return DSSProjectGit(self.client, self.project_key)

    ########################################################
    # Data Quality
    ########################################################

    def get_data_quality_status(self, only_monitored=True):
        """
        Get the aggregated quality status of a project with the list of the datasets and their associated status

        :param only_monitored: boolean to retrieve only monitored dataset, default to True.

        :returns: The dict of data quality dataset statuses.
        :rtype: dict with DATASET_NAME as key
        """
        return self.client._perform_json("GET", "/projects/%s/data-quality/status" % self.project_key, params={"onlyMonitored": only_monitored})

    def get_data_quality_timeline(self, min_timestamp=None, max_timestamp=None):
        """
        Get the list of quality status aggregated per day during the timeframe [min_timestamp, max_timestamp]. It includes the current & worst outcome for each days and the details of the datasets runs within the period, also includes previous deleted monitored datasets with the mention "(deleted)" at the end of their id.
        Default parameters include the timeframe for the last 14 days.

        :param int min_timestamp: timestamp representing the beginning of the timeframe
        :param int max_timestamp: timestamp representing the end of the timeframe

        :returns: list of datasets per day in the timeline
        :rtype: list of dict
        """
        return self.client._perform_json("GET", "/projects/%s/data-quality/timeline" % self.project_key, params={"minTimestamp": min_timestamp, "maxTimestamp": max_timestamp})

    def list_test_scenarios(self):
        """
        Lists all the test scenarios of a DSS Project
        :return: list all test scenarios of a project
        :rtype: list of :class:`DSSScenario`
        """
        scenarios = self.client._perform_json("GET", "/projects/%s/scenarios/" % self.project_key)
        return [DSSScenario(self.client, self.project_key, scenario["id"]) for scenario in scenarios if scenario.get("markedAsTest")]

    def get_testing_status(self, bundle_id=None):
        """
        Get the testing status of a DSS Project. It combines the last run outcomes of all the test scenarios defined on the project, considering the worst outcome as a final result.
        :param (optional) string bundle_id : if the project is on automation node, you can specify a bundle_id to filter only on the last
        scenario runs when this bundle was active
        :returns: A :class:`dataikuapi.dss.scenario.DSSTestingStatus` object handle
        """

        return DSSTestingStatus(self.client._perform_json("GET", "/projects/%s/scenarios/testing-status" % self.project_key,  params={"bundleId": bundle_id}))

    ########################################################
    # Project Standards
    ########################################################

    def start_run_project_standards_checks(self, check_ids=None):
        """
        Run the Project Standards checks associated to the project.

        If `check_ids` is None, the scopes associated to the project will be used to fetch the check ids.
        The saved report associated with the project, accessible with :meth:`get_project_standards_last_report`, is updated only if `check_ids` and `bundle_id` are None.

        :param check_ids: List of explicit checks to run. If None, the scopes associated to the project will be used to fetch the check ids.
        :type check_ids: (List[str] | None)
        :return: a :class:`dataikuapi.dss.future.DSSFuture` tracking the progress of the checks. Call
                   :meth:`~dataikuapi.dss.future.DSSFuture.wait_for_result` on the returned object
                   to wait for completion (or failure). The completed object will be an instance of :class:`.DSSProjectStandardsRunReport`
        :rtype: :class:`dataikuapi.dss.future.DSSFuture`
        """
        future_response = self.client._perform_json(
            "POST",
            "/projects/{}/project-standards/actions/run".format(self.project_key),
            params={"checkIds": check_ids},
        )
        return DSSFuture(
            self.client,
            future_response.get("jobId", None),
            result_wrapper=lambda raw_result: DSSProjectStandardsRunReport(self.client, raw_result),
        )

    def get_project_standards_last_report(self):
        """
        Get the latest Project Standards report of the project.

        The report is updated each time Project Standards is run on the project (not a bundle) using the associated scopes.
        See :meth:`start_run_project_standards_checks`.

        :return: The last report if it exists, None if checks have never been run on this project
        :rtype: (DSSProjectStandardsRunReport | None)
        """
        raw_report = self.client._perform_http(
            "GET", "/projects/{}/project-standards/last-report".format(self.project_key)
        )
        return DSSProjectStandardsRunReport(self.client, raw_report.json()) if raw_report.text else None

    def get_project_standards_scopes(self):
        """
        Get the names of the scopes associated to the project, in configured order.

        When multiple scopes are disabled, only the first matching scope is returned.
        If no scope matches, the default scope is returned.

        :returns: The scope names.
        :rtype: list[str]
        """
        return self.client._perform_json("GET", "/projects/{}/project-standards/scopes".format(self.project_key))

    ########################################################
    # Plugins
    ########################################################

    def list_plugins_usages(self):
        """
        Get the list of usages of each plugin used in this project.

        .. note::

            This call requires an API key with either:

            * DSS admin permissions
            * tied to a user with admin privileges on the project

        :returns: A list of :class:`DSSPluginUsagesListItem` objects
        :rtype: list
        """
        return [DSSPluginUsagesListItem(usages) for usages in self.client._perform_json("GET", "/projects/%s/plugins/usages" % self.project_key)]

    ################
    # Agent review
    ################
    def list_agent_reviews(self, as_type="listitems"):
        """
        List all agent reviews defined in this project.

        :param str as_type: Type of objects to return. Can be 'listitems' (default) or 'objects'.
        :returns: The list of agent reviews. Each one is a handle to interact with the review.
        :rtype: if as_type=listitems, each review as a :class:`dataikuapi.dss.agent_review.DSSAgentReviewListItem`.
                if as_type=objects, each review is returned as a :class:`dataikuapi.dss.agent_review.DSSAgentReview`.
        """
        items = self.client._perform_json("GET", "/projects/%s/agent-reviews/reviews" % self.project_key)
        if as_type == "listitems":
            return [DSSAgentReviewListItem(self.client, self.project_key, item) for item in items]
        if as_type == "objects":
            return [DSSAgentReview(self.client, self.project_key, item) for item in items]

    def get_agent_review(self, agent_review_id):
        """
        Get a handle to interact with a specific agent review.

        :param str agent_review_id: The unique identifier of the agent review.
        :returns: A handle to interact with the specified agent review.
        :rtype: :class:`dataikuapi.dss.agent.DSSAgentReview`
        """
        review = self.client._perform_json("GET", "/projects/%s/agent-reviews/reviews/%s" % (self.project_key, agent_review_id))
        return DSSAgentReview(self.client, self.project_key, review)

    def create_agent_review(self, review_name):
        """
        Create a new agent review in this project.

        :param str review_name: The name for the new agent review. This does not need to be unique.
        :returns: A handle to interact with the newly created agent review.
        :rtype: :class:`dataikuapi.dss.agent.DSSAgentReview`
        """
        body = {
            "projectKey": self.project_key,
            "name": review_name
        }
        ret = self.client._perform_json(
            "POST", "/projects/%s/agent-reviews/reviews" % self.project_key, body=body
        )
        return DSSAgentReview(self.client, self.project_key, ret)


class TablesImportDefinition(object):
    """
    Temporary structure holding the list of tables to import
    """

    def __init__(self, client, project_key):
        """Do not call this directly, use :meth:`DSSProject.init_tables_import`"""
        self.client = client
        self.project_key = project_key
        self.keys = []

    def add_hive_table(self, hive_database, hive_table):
        """Add a Hive table to the list of tables to import

        :param str hive_database: the name of the Hive database
        :param str hive_table: the name of the Hive table
        """
        self.keys.append({
            "connectionName": "@virtual(hive-jdbc):" + hive_database,
            "name": hive_table
        })

    def add_sql_table(self, connection, schema, table, catalog=None):
        """Add a SQL table to the list of tables to import

        :param str connection: the name of the SQL connection
        :param str schema: the schema of the table
        :param str table: the name of the SQL table
        :param str catalog: the database of the SQL table. Leave to None to use the default database associated with the connection
        """
        self.keys.append({
            "connectionName": connection,
            "schema": schema,
            "name": table,
            "catalog": catalog
        })

    def add_iceberg_table(self, connection, namespace, table):
        """Add a Iceberg table to the list of tables to import

        :param str connection: the name of the Iceberg connection
        :param str namespace: the namespace of the table
        :param str table: the name of the table
        """
        self.keys.append({
            "connectionName": connection,
            "namespace": namespace,
            "name": table
        })

    def add_elasticsearch_index_or_alias(self, connection, index_or_alias):
        """Add an Elastic Search index or alias to the list of tables to import"""
        self.keys.append({"connectionName": connection, "name": index_or_alias})

    def prepare(self):
        """
        Run the first step of the import process. In this step, DSS will check
        the tables whose import you have requested and prepare dataset names and
        target connections

        :returns: an object that allows you to finalize the import process
        :rtype: :class:`TablesPreparedImport`

        """
        ret = self.client._perform_json("POST", "/projects/%s/datasets/tables-import/actions/prepare-from-keys" % (
            self.project_key),
                                        body={"keys": self.keys})

        future = self.client.get_future(ret["jobId"])
        future.wait_for_result()
        return TablesPreparedImport(self.client, self.project_key, future.get_result())


class TablesPreparedImport(object):
    """Result of preparing a tables import. Import can now be finished"""

    def __init__(self, client, project_key, candidates):
        """Do not call this directly, use :meth:`DSSProject.init_tables_import` and then prepare"""
        self.client = client
        self.project_key = project_key
        self.candidates = candidates

    def execute(self):
        """
        Starts executing the import in background and returns a :class:`dataikuapi.dss.future.DSSFuture`
        to wait on the result

        :returns: a future to wait on the result
        :rtype: :class:`dataikuapi.dss.future.DSSFuture`
        """
        ret = self.client._perform_json("POST", "/projects/%s/datasets/tables-import/actions/execute-from-candidates" % (self.project_key),
                body = self.candidates)
        return DSSFuture.from_resp(self.client, ret)


class DSSProjectSettings(object):
    """Settings of a DSS project"""

    def __init__(self, client, project_key, settings):
        """Do not call directly, use :meth:`DSSProject.get_settings`"""
        self.client = client
        self.project_key = project_key
        self.settings = settings

    def get_raw(self):
        """Gets all settings as a raw dictionary. This returns a reference to the raw settings, not a copy,
        so changes made to the returned object will be reflected when saving.

        :rtype: dict
        """
        return self.settings

    def set_python_code_env(self, code_env_name):
        """Sets the default Python code env used by this project

        :param str code_env_name: Identifier of the code env to use. If None, sets the project to use the builtin
            Python env
        """
        if code_env_name is None:
            self.settings["settings"]["codeEnvs"]["python"]["useBuiltinEnv"] = True
            self.settings["settings"]["codeEnvs"]["python"]["mode"] = "USE_BUILTIN_MODE"
        else:
            self.settings["settings"]["codeEnvs"]["python"]["useBuiltinEnv"] = False
            self.settings["settings"]["codeEnvs"]["python"]["envName"] = code_env_name
            self.settings["settings"]["codeEnvs"]["python"]["mode"] = "EXPLICIT_ENV"

    def set_r_code_env(self, code_env_name):
        """Sets the default R code env used by this project

        :param str code_env_name: Identifier of the code env to use. If None, sets the project to use the builtin R env
        """
        if code_env_name is None:
            self.settings["settings"]["codeEnvs"]["r"]["useBuiltinEnv"] = True
            self.settings["settings"]["codeEnvs"]["r"]["mode"] = "USE_BUILTIN_MODE"
        else:
            self.settings["settings"]["codeEnvs"]["r"]["useBuiltinEnv"] = False
            self.settings["settings"]["codeEnvs"]["r"]["envName"] = code_env_name
            self.settings["settings"]["codeEnvs"]["r"]["mode"] = "EXPLICIT_ENV"

    def set_container_exec_config(self, config_name):
        """Sets the default containerized execution config used by this project

        :param str config_name: Identifier of the containerized execution config to use. If None, sets the project
            to use local execution
        """
        if config_name is None:
            self.settings["settings"]["container"]["containerMode"] = "NONE"
        else:
            self.settings["settings"]["container"]["containerMode"] = "EXPLICIT_CONTAINER"
            self.settings["settings"]["container"]["containerConf"] = config_name

    def set_k8s_cluster(self, cluster, fallback_cluster=None):
        """Sets the Kubernetes cluster used by this project

        :param str cluster: Identifier of the cluster to use. May use variables expansion. If None, sets the project
                            to use the globally-defined cluster
        :param str fallback_cluster: Identifier of the cluster to use if the variable used for "cluster" does not exist
            (defaults to **None**)
        """
        if cluster is None:
            self.settings["settings"]["k8sCluster"]["clusterMode"] = "INHERIT"
        else:
            self.settings["settings"]["k8sCluster"]["clusterMode"] = "EXPLICIT_CLUSTER"
            self.settings["settings"]["k8sCluster"]["clusterId"] = cluster
            self.settings["settings"]["k8sCluster"]["defaultClusterId"] = fallback_cluster

    def set_cluster(self, cluster, fallback_cluster=None):
        """Sets the Hadoop/Spark cluster used by this project

        :param str cluster: Identifier of the cluster to use. May use variables expansion. If None, sets the project
                            to use the globally-defined cluster
        :param str fallback_cluster: Identifier of the cluster to use if the variable used for "cluster" does not exist
            (defaults to **None**)
        """
        if cluster is None:
            self.settings["settings"]["cluster"]["clusterMode"] = "INHERIT"
        else:
            self.settings["settings"]["cluster"]["clusterMode"] = "EXPLICIT_CLUSTER"
            self.settings["settings"]["cluster"]["clusterId"] = cluster
            self.settings["settings"]["cluster"]["defaultClusterId"] = fallback_cluster

    def add_exposed_object(self, object_type, object_id, target_project):
        """
        Exposes an object from this project to another project.
        Does nothing if the object was already exposed to the target project

        :param str object_type: type of the object to expose
        :param str object_id: id of the object to expose
        :param str target_project: id of the project in which to expose the object
        """
        found_eo = None
        for eo in self.settings["exposedObjects"]["objects"]:
            if eo["type"] == object_type and eo["localName"] == object_id:
                found_eo = eo
                break

        if found_eo is None:
            found_eo = {"type": object_type, "localName": object_id, "rules": []}
            self.settings["exposedObjects"]["objects"].append(found_eo)

        already_exists = False
        for rule in found_eo["rules"]:
            if rule["targetProject"] == target_project:
                already_exists = True
                break

        if not already_exists:
            found_eo["rules"].append({"targetProject": target_project})

    def save(self):
        """Saves back the settings to the project"""

        self.client._perform_empty("PUT", "/projects/%s/settings" % (self.project_key),
                                   body=self.settings)


class DSSProjectGit(object):
    """Handle to manage the git repository of a DSS project (fetch, push, pull, ...)"""

    def __init__(self, client, project_key):
        """Do not call directly, use :meth:`DSSProject.get_project_git`"""
        self.client = client
        self.project_key = project_key

    def get_status(self):
        """
        Get the current state of the project's git repository.

        :return: 
            A dict containing the following keys:

            - **currentBranch** (*str*): The currently checked-out Git branch.
            - **remotes** (*list*): A list of configured remotes, each being a dict with:
                - **name** (*str*): The remote name (e.g. "origin").
                - **url** (*str*): The remote repository URL.

            - **trackingCount** (*dict*): The number of commits the local branch is ahead/behind its tracked remote branch.
            - **clean** (*bool*): Whether the working directory is clean (no changes).
            - **hasUncommittedChanges** (*bool*): Whether there are uncommitted changes.
            - **added** (*list*): Files staged as newly added.
            - **changed** (*list*): Files staged as modified.
            - **removed** (*list*): Files staged as removed.
            - **missing** (*list*): Files missing from disk but still tracked.
            - **modified** (*list*): Files modified but not staged.
            - **conflicting** (*list*): Files with merge conflicts.
            - **untracked** (*list*): Untracked files.
            - **untrackedFolders** (*list*): Untracked folders.
            - **originProjectKey** (*str*): The key of the origin project from which this project was duplicated from.
            - **trackingCountWithOriginProject** (*dict*): The number of commits ahead/behind relative to the origin project repository, with keys:
                - **ahead** (*int*): Number of commits ahead of the origin project.
                - **behind** (*int*): Number of commits behind the origin project.

        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s/git/status" % self.project_key)

    def get_remote(self, name="origin"):
        """
        Get the URL of the remote repository.

        :param: str name: The name of the remote. Defaults to "origin".
        :return: The URL of the remote origin if set, None otherwise.
        :rtype: str or None
        """
        resp = self.client._perform_json("GET", "/projects/%s/git/remotes/%s" % (self.project_key, name))
        return resp["url"] if "url" in resp else None

    def set_remote(self, url, name="origin"):
        """
        Set the URL of the remote repository.

        :param: str name: The name of the remote to set. Defaults to "origin".
        :param str url: The URL of the remote repository (git@github.com:user/repo.git).
        """
        self.client._perform_json("POST", "/projects/%s/git/remotes/%s" % (self.project_key, name), body={"url": url})

    def remove_remote(self, name="origin"):
        """
        Remove the remote origin of the project's git repository.

        :param: str name: The name of the remote to remove. Defaults to "origin".
        """
        self.client._perform_json("DELETE", "/projects/%s/git/remotes/%s" % (self.project_key, name))

    def list_branches(self, remote=False):
        """
        List all branches (local only or local & remote) of the project's git repository.

        :param bool remote: Whether to include remote branches.
        :return: A list of branch names.
        :rtype: list
        """
        return self.client._perform_json("GET", "/projects/%s/git/branches" % self.project_key, params={"remote": remote})

    def create_branch(self, branch_name, commit=None, duplicate_project=False, target_project_key=None, target_project_folder_id=None):
        """
        Create a new local branch on the project's git repository and switches to it.

        :param str branch_name: The name of the branch to create.
        :param str commit: Optional. Hash of a commit to create the branch from.
        :param bool duplicate_project: Optional. If True (recommended), a new project is created as a duplicate with the new branch. Defaults to False.
        :param str target_project_key: Optional. Key of the target project where the branch should be created. If not provided and  `duplicate_project` is True,
                                    the new project key will default to the current project key appended with the branch name.
        :param str target_project_folder_id: Optional. The target project folder id to create the project into

        :return: A dict containing keys 'success' and 'output' with information about the command execution.
        :rtype: dict
        """
        return self.client._perform_json("POST", "/projects/%s/git/branches/" % self.project_key, body={"name": branch_name, "commit": commit, "duplicateProject": duplicate_project, "targetProjectKey": target_project_key, "targetProjectFolderId": target_project_folder_id})

    def delete_branch(self, branch_name, force_delete=False, remote=False, delete_remotely=False):
        """
        Delete a local or remote branch on the project's git repository.

        :param str branch_name: The name of the branch to delete.
        :param bool remote: True if the branch to delete is a remote branch; False if it's a local branch.
        :param bool delete_remotely: True to delete a remote branch both locally and remotely; False to delete the remote branch on the local repository only.
        :param bool force_delete: True to force the deletion even if some commits have not been pushed; False to fail in case some commits have not been pushed.
        """
        self.client._perform_json("POST", "/projects/%s/git/actions/deleteBranch" % self.project_key, body={"name": branch_name, "remote": remote, "deleteRemotely": delete_remotely, "forceDelete": force_delete})

    def get_current_branch(self):
        """
        Get the name of the current branch

        :return: The name of the current branch
        :rtype: str
        """
        resp = self.client._perform_json("GET", "/projects/%s/git/current-branch" % self.project_key)
        return resp["name"] if "name" in resp else None

    def list_tags(self):
        """
        Lists all existing tags.

        :return: A list of dict objects, each one containing the following keys: 'name', 'shortName', 'commit' (hash of the commit associated with the tag),
          'annotations' and 'readOnly'.
        :rtype: list
        """
        return self.client._perform_json("GET", "/projects/%s/git/tags" % self.project_key)

    def create_tag(self, name, reference="HEAD", message=""):
        """
        Create a tag for the specified or current reference.

        :param str name: The name of the tag to create.
        :param str reference: ID of a commit to tag. Defaults to HEAD.
        """
        self.client._perform_json("POST", "/projects/%s/git/tags/" % self.project_key, body={"name": name, "reference": reference, "message": message})

    def delete_tag(self, name):
        """
        Remove a tag from the local repository

        :param str name: The name of the tag to delete.
        """
        self.client._perform_json("POST", "/projects/%s/git/actions/deleteTag" % self.project_key, body={"name": name})

    def switch(self, branch_name):
        """
        Switch the current repository to the specified branch.

        :param str branch_name: The name of the branch to switch to.
        :return: A dict containing keys 'success', 'messages', 'output' with information about the command execution.
        :rtype: dict
        """
        return self.client._perform_json("POST", "/projects/%s/git/actions/switchBranch" % self.project_key, params={"branchName": branch_name})

    def checkout(self, branch_name):
        """
        Switch the current repository to the specified branch (identical to`switch`)

        :param str branch_name: The name of the branch to checkout.
        :return: A dict containing keys 'success', 'messages', 'output' with information about the command execution.
        :rtype: dict
        """
        return self.switch(branch_name)

    def fetch(self):
        """
        Fetch branches and/or tags (collectively, "refs") from the remote repository to the project's git repository.

        :return: A dict containing keys 'success', 'logs', 'output' with information about the command execution.
        :rtype: dict
        """
        return self.client._perform_json("POST", "/projects/%s/git/actions/fetch" % self.project_key)

    def pull(self, branch_name=None):
        """
        Incorporate changes from a remote repository into the current branch on the project's git repository.

        :param str branch_name: The name of the branch to pull. If None, pull from the current branch.
        :return: A dict containing keys 'success', 'logs', 'output' with information about the command execution.
        :rtype: dict
        """
        return self.client._perform_json("POST", "/projects/%s/git/actions/pullRebase" % self.project_key, params={"branchName": branch_name})

    def push(self, branch_name=None):
        """
        Update the remote repository with the project's local commits.

        :param str branch_name: The name of the branch to push. If None, push commits from the current branch.
        :return: A dict containing keys 'success', 'logs', 'output' with information about the command execution.
        :rtype: dict
        """
        return self.client._perform_json("POST", "/projects/%s/git/actions/push" % self.project_key, params={"branchName": branch_name})

    def log(self, path=None, start_commit=None, count=1000):
        """
        List commits in the project's git repository.

        :param str path: Path to filter the logs (optional). If specified, only commits impacting files located in the provided path are returned.
        :param str start_commit: ID of the first commit to list. Use the value found in the `nextCommit` field from a previous response (optional).
        :param int count: Maximum number of commits to return (20 by default).
        :return: A dict containing a key `entries` and optionally a second key `nextCommit` if there are more commits.
        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s/git/actions/log" % self.project_key, params={"path": path, "startCommit": start_commit, "count": count})

    def diff(self, commit_from=None, commit_to=None):
        """
        Show changes between the working copy and the last commit (commit_from=None, commit_to=None),
        between two commits (commit_from=SOME_ID, commit_to=SOME_ID), or made in a given commit (commit_from=SOME_ID, commit_to=None).

        :param str commit_from: ID of the first commit or None
        :param str commit_to: ID of the second commit or None
        :return: A containing containing the following keys: 'commitFrom' (dict), 'commitTo' (dict), 'addedLines' (int),  'removedLines' (int), 'changedFiles' (int), 'entries' (array of dict)
        :rtype: dict
        """
        return self.client._perform_json("GET", "/projects/%s/git/actions/diff" % self.project_key, params={"commitFrom": commit_from, "commitTo": commit_to})

    def commit(self, message):
        """
        Commit pending changes in the project's git repository with the given message.

        Note: Untracked tracked are automatically added before committing.

        :param str message: The commit message.
        """
        self.client._perform_json("POST", "/projects/%s/git/actions/commit" % self.project_key, body={"message": message})

    def revert_to_revision(self, commit):
        """
        Revert the project content to the supplied revision.

        :param str commit: Hash of a valid commit as returned by the log method.
        :return: A dict containing a key 'success' and optionally a second key 'logs' with information about the command execution.
        :rtype: dict
        """
        return self.client._perform_json("POST", "/projects/%s/git/actions/revertToRevision" % self.project_key, params={"commit": commit})

    def revert_commit(self, commit):
        """
        Revert the changes that the specified commit introduces

        :param str commit: ID of a valid commit as returned by the log method.
        :return: A dict containing the following keys: 'success' and optionally 'logs' with information about the command execution.
        :rtype: dict
        """
        return self.client._perform_json("POST", "/projects/%s/git/actions/revertCommit" % self.project_key, params={"commit": commit})

    def reset_to_head(self):
        """
        Drop uncommitted changes in the project's git repository (hard reset to HEAD).
        """
        self.client._perform_json("POST", "/projects/%s/git/actions/resetToLocalHeadState" % self.project_key)

    def reset_to_upstream(self):
        """
        Drop local changes in the project's git repository and hard reset to the upstream branch.
        """
        self.client._perform_json("POST", "/projects/%s/git/actions/resetToRemoteHeadState" % self.project_key)

    def drop_and_rebuild(self, i_know_what_i_am_doing=False):
        """
        Fully drop the current git repositoty and rebuild from scratch a new one.
        CAUTION: ALL HISTORY WILL BE LOST. ONLY CALL THIS METHOD IF YOU KNOW WHAT YOU ARE DOING.

        :param bool i_know_what_i_m_doing: True if you really want to wipe out all git history for this project.
        """
        if i_know_what_i_am_doing:
            self.client._perform_json("POST", "/projects/%s/git/actions/dropAndRebuild" % self.project_key, params={"iKnowWhatIAmDoing": True})
        else:
            raise Exception("Set argument 'i_know_what_i_am_doing' to True to confirm you really want to wipe out all git history.")

    def list_libraries(self):
        """
        Get the list of all external libraries for this project

        :return: A list of external libraries.
        :rtype: list
        """
        return self.client._perform_json("GET", "/projects/%s/git/lib-git-refs/" % self.project_key)

    def add_library(self, repository, local_target_path, checkout, path_in_git_repository="", add_to_python_path=True, login=None, password=None, as_type="dict", skip_soft_limit=False, excluded_files=None):
        """
        Add a new external library to the project and pull it.

        :param str repository: The remote repository.
        :param str local_target_path: The local target path (relative to root of libraries).
        :param str checkout: The branch, commit, or tag to check out.
        :param str path_in_git_repository: The path in the git repository.
        :param bool add_to_python_path: Whether to add the reference to the Python path.
        :param str login: The remote repository login, for HTTPS repository (defaults to **None**).
        :param str password: The remote repository password, for HTTPS repository (defaults to **None**).
        :param str as_type: The type of return. It can be 'dict' (default) or 'object'.
        :param bool skip_soft_limit: Whether to skip the repository soft size limit check (defaults to **False**).
        :param list excluded_files: Gitignore-style patterns to exclude from the library. If **None**, use the server default; an empty list excludes nothing (defaults to **None**).
        :return: A handle on the operation representing the pull process
        :rtype: if as_type = 'object', it returns :class:`dataikuapi.dss.future.DSSFuture`. if as_type = 'dict', it returns a dict with a 'jobId' key.
        """
        if as_type != "dict" and as_type != "object":
            raise ValueError("Unknown as_type")
        body = {
            "repository": repository,
            "login": login,
            "password": password,
            "pathInGitRepository": path_in_git_repository,
            "localTargetPath": local_target_path,
            "checkout": checkout,
            "addToPythonPath": add_to_python_path,
            "skipSoftLimit": skip_soft_limit
        }
        if excluded_files is not None:
            body["excludedFiles"] = excluded_files
        future_resp = self.client._perform_json("POST", "/projects/%s/git/lib-git-refs/" % self.project_key, body=body)
        if as_type == 'object':
            return DSSFuture.from_resp(self.client, future_resp)
        return future_resp

    def set_library(self, git_reference_path, remote, remotePath, checkout, login=None, password=None, excluded_files=None):
        """
        Set an existing external library.

        :param str git_reference_path: The path of the external library.
        :param str remote: The remote repository.
        :param str remotePath: The path in the git repository.
        :param str checkout: The branch, commit, or tag to check out.
        :param str login: The remote repository login, for HTTPS repository (defaults to **None**).
        :param str password: The remote repository password, for HTTPS repository (defaults to **None**).
        :param list excluded_files: Gitignore-style patterns to exclude from the library. If **None**, keep the current list; an empty list excludes nothing (defaults to **None**).
        :return: The path of the external library.
        :rtype: str
        """
        body = {
            "repository": remote,
            "login": login,
            "password": password,
            "pathInGitRepository": remotePath,
            "checkout": checkout,
        }
        if excluded_files is not None:
            body["excludedFiles"] = excluded_files
        return self.client._perform_json("PUT", "/projects/" + self.project_key + "/git/lib-git-refs/" + git_reference_path, body=body)

    def remove_library(self, git_reference_path, delete_directory):
        """
        Remove an external library from the project.

        :param str git_reference_path: The path of the external library.
        :param bool delete_directory: Whether to delete the local directory associated with the reference.
        """
        params = {"deleteDirectory": delete_directory}
        self.client._perform_json("DELETE", "/projects/" + self.project_key + "/git/lib-git-refs/" + git_reference_path, params=params)

    def reset_library(self, git_reference_path, skip_soft_limit=False):
        """
        Reset the contents of the external library to match the specified
        Git reference (typically a branch or tag). It discards any local modifications.

        Internally it pulls the latest changes from the remote reference and override any local changes
        in the external library.

        :param str git_reference_path: The path of the external library to reset.
        :param bool skip_soft_limit: Whether to skip the repository soft size limit check (defaults to **False**).
        :return: a :class:`dataikuapi.dss.future.DSSFuture` representing the reset process
        :rtype: :class:`dataikuapi.dss.future.DSSFuture`
        """
        body = {
            "gitRef": git_reference_path,
            "skipSoftLimit": skip_soft_limit
        }
        future_resp = self.client._perform_json("POST", "/projects/" + self.project_key + "/git/lib-git-refs/action/reset", body=body)
        return DSSFuture.from_resp(self.client, future_resp)

    def push_library(self, git_reference_path, commit_message):
        """
        Push changes to the external library

        :param str git_reference_path: The path of the external library.
        :param str commit_message: The commit message for the push.
        :return: a :class:`dataikuapi.dss.future.DSSFuture` representing the push process
        :rtype: :class:`dataikuapi.dss.future.DSSFuture`
        """
        body = {"gitRef": git_reference_path, "commitMessage": commit_message}
        future_resp = self.client._perform_json("POST", "/projects/" + self.project_key + "/git/lib-git-refs/action/push", body=body)
        return DSSFuture.from_resp(self.client, future_resp)

    def push_all_libraries(self, commit_message):
        """
        Push changes for all libraries in the project.

        :param str commit_message: The commit message for the push.
        :return: a :class:`dataikuapi.dss.future.DSSFuture` representing the push process
        :rtype: :class:`dataikuapi.dss.future.DSSFuture`
        """
        body = {"commitMessage": commit_message}
        future_resp = self.client._perform_json("POST", "/projects/" + self.project_key + "/git/actions/git-refs/push-all", body=body)
        return DSSFuture.from_resp(self.client, future_resp)

    def reset_all_libraries(self, skip_soft_limit=False):
        """
        Reset changes for all libraries in the project.
        :param bool skip_soft_limit: Whether to skip the repository soft size limit check (defaults to **False**).
        :return: a :class:`dataikuapi.dss.future.DSSFuture` representing the reset process
        :rtype: :class:`dataikuapi.dss.future.DSSFuture`
        """
        body = {
            "skipSoftLimit": skip_soft_limit
        }
        future_resp = self.client._perform_json("POST", "/projects/" + self.project_key + "/git/actions/git-refs/reset-all", body=body)
        return DSSFuture.from_resp(self.client, future_resp)


class JobDefinitionBuilder(object):
    """
    Helper to run a job. Do not create this class directly, use :meth:`DSSProject.new_job`
    """

    def __init__(self, project, job_type="NON_RECURSIVE_FORCED_BUILD"):
        self.project = project
        self.definition = {'type': job_type, 'refreshHiveMetastore': False, 'outputs': [], 'autoUpdateSchemaBeforeEachRecipeRun': False}

    def with_type(self, job_type):
        """
        Sets the build type

        :param job_type: the build type for the job  RECURSIVE_BUILD, NON_RECURSIVE_FORCED_BUILD,
                            RECURSIVE_FORCED_BUILD, RECURSIVE_MISSING_ONLY_BUILD
        """
        self.definition['type'] = job_type
        return self

    def with_refresh_metastore(self, refresh_metastore):
        """
        Sets whether the hive tables built by the job should have their definitions
        refreshed after the corresponding dataset is built

        :param bool refresh_metastore:
        """
        self.definition['refreshHiveMetastore'] = refresh_metastore
        return self

    def with_output(self, name, object_type=None, object_project_key=None, partition=None):
        """
        Adds an item to build in this job

        :param name: name of the output object
        :param object_type: type of object to build from: DATASET, MANAGED_FOLDER, SAVED_MODEL, STREAMING_ENDPOINT,\
            KNOWLEDGE_BANK
            (defaults to **None**)
        :param object_project_key: PROJECT_KEY for the project that contains the object to build (defaults to **None**)
        :param partition: specify partition to build (defaults to **None**)
        """
        self.definition['outputs'].append(
            {'type': object_type, 'id': name, 'projectKey': object_project_key, 'partition': partition})
        return self

    def with_auto_update_schema_before_each_recipe_run(self, auto_update_schema_before_each_recipe_run):
        """
        Sets whether the schema should be auto updated before each recipe run

        :param bool auto_update_schema_before_each_recipe_run:
        """
        self.definition['autoUpdateSchemaBeforeEachRecipeRun'] = auto_update_schema_before_each_recipe_run
        return self

    def get_definition(self):
        """Gets the internal definition for this job"""
        return self.definition

    def start(self):
        """
        Starts the job, and return a :class:`dataikuapi.dss.job.DSSJob` handle to interact with it.

        You need to wait for the returned job to complete

        :returns: a job handle
        :rtype: :class:`dataikuapi.dss.job.DSSJob`
        """
        job_def = self.project.client._perform_json("POST",
                                                    "/projects/%s/jobs/" % self.project.project_key,
                                                    body=self.definition)
        return DSSJob(self.project.client, self.project.project_key, job_def['id'])

    def start_and_wait(self, no_fail=False):
        """
        Starts the job, waits for it to complete and returns a :class:`dataikuapi.dss.job.DSSJob` handle to interact
        with it

        Raises if the job failed.

        :param no_fail: if True, does not raise if the job failed (defaults to **False**).
        :returns: A job handle
        :rtype: :class:`dataikuapi.dss.job.DSSJob`
        """
        job = self.start()
        waiter = DSSJobWaiter(job)
        waiter.wait(no_fail)
        return job


class DocumentTemplateRenderingResponse(object):
    """
    Result of rendering a document template
    """
    def __init__(self, client, project_key, raw):
        """
        Do not instantiate directly, use :meth:`dataikuapi.dss.project.DSSProject.render_document_template`
        """
        self.client = client
        self.project_key = project_key
        self._raw = raw

    def get_raw(self):
        """
        :returns: The raw object returned by the rendering API.
        :rtype: dict
        """
        return self._raw

    @property
    def ok(self):
        """
        :returns: The outcome of the document templating rendering.
        :rtype: bool
        """
        return self._raw["ok"]

    @property
    def error(self):
        """
        :returns: The error if rendering failed.
        :rtype: str
        """
        return self._raw["error"]

    @property
    def document(self):
        """
        :returns: The rendered template as a document reference.
        :rtype: :class:`DocumentRef`
        """
        if not self.ok:
            raise Exception("Cannot get output document from a failed rendering: %s" % self.error)
        if not "documentRef" in self._raw:
            raise Exception("No output document ref available in the rendering response")

        document_ref = self._raw["documentRef"]
        if document_ref.get("type") == "managed_folder":
            managed_folder_ref = document_ref.get("managedFolderRef") or document_ref.get(
                "managedFolderId"
            )
            if not managed_folder_ref:
                raise Exception("No output managed folder ref/id available in the document ref")
            if not "filePath" in document_ref:
                raise Exception("No output file path available in the document ref")
            return ManagedFolderDocumentRef(
                document_ref["filePath"],
                managed_folder_ref,
                mime_type=document_ref.get("mimeType"))
        elif document_ref.get("type") == "inline_document":
            if not "content" in document_ref:
                raise Exception("No content available in the document ref")
            return InlineDocumentRef(
                document_ref["content"],
                document_ref.get("contentType", InlineDocumentRef.CONTENT_TYPE_PLAIN_TEXT),
                mime_type=document_ref.get("mimeType"))
        else:
            return document_ref

    def stream(self):
        """
        Get the rendered template as a binary stream.

        :returns: A file-like object with a read() method.
        :rtype: :class:`IOBase`
        """
        if not self.ok:
            raise Exception("Cannot stream document from a failed rendering: %s" % self.error)
        if not "documentRef" in self._raw:
            raise Exception("No output document ref available in the rendering response")
        document = self.document
        if isinstance(document, ManagedFolderDocumentRef):
            project = self.client.get_project(self.project_key)
            folder = project.get_managed_folder(document.managed_folder_ref)
            response = folder.get_file(document.file_path)
            response.raise_for_status()
            if document.mime_type == "text/plain":
                return io.StringIO(response.content.decode("utf-8"))
            else:
                return io.BytesIO(response.content)
        elif isinstance(document, InlineDocumentRef):
            if document.is_base64():
                return io.BytesIO(document.as_bytes())
            else:
                return io.StringIO(document.as_string())
        else:
            raise Exception("Unsupported document type %s" % document.__class__.__name__)

    def text(self):
        """
        Get the rendered template as text. Only usable with plain text documents.

        :returns: Plain text document contents
        :rtype: str
        """
        content = self.stream()
        document = self.document
        if document.mime_type != "text/plain":
            raise Exception("text() is only available for plain text documents, use stream() instead")
        return content.read()

    def download_to_file(self, path):
        """
        Save the rendered template to a local file.

        :param path: the path where to store the output
        :type path: str
        :returns: None
        """
        content = self.stream()
        open_mode = 'w'
        if isinstance(content, io.BytesIO):
            open_mode += 'b'
        with open(path, open_mode) as f:
            f.write(content.read())
