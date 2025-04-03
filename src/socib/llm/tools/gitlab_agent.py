#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import os
import json
import gitlab
import asyncio
import logging.config
import threading
from typing import Optional
from langchain_core.tools import tool

from socib.config.config import CACHE_PATH, LOGGING
from socib.llm.agents.agent import BaseAgent
from socib.llm.annotations import singleton

logging.config.dictConfig(LOGGING)
logger = logging.getLogger(__name__)


PROJECTS_CACHE_FILE = os.path.join(CACHE_PATH, "gitlab_projects.json")
PROJECT_DETAILS_CACHE_FILE = os.path.join(CACHE_PATH, "gitlab_project_details.json")

@singleton
class GitlabAgent (BaseAgent):
    """
    TODO doc
    """

    def __init__(self):
        super().__init__(name="gitlab_agent")
        logger.debug("[GitlabAgent] entering method")
        self.url = os.environ.get("GITLAB_URL", default="CREATE_ENV_VAR_GITLAB_URL")
        self.private_token = os.environ.get("GITLAB_API_TOKEN", default="CREATE_ENV_VAR_GITLAB_API_TOKEN")  
        self.client = gitlab.Gitlab(url=self.url, private_token=self.private_token)
        self.client.auth()

        self.cicd_file_list = [".gitlab-ci.yml", "docker-compose.yml", ".gitignore"]
        self.project_details = {}
        self.gitlab_projects = self.load_projects_from_disk()  # Load cached projects
        self.project_details = self.load_project_details_from_disk()

        self.update_projects_async()  # Start async update in background
        self.update_project_details_async()

    def load_projects_from_disk(self):
        """Loads GitLab projects from a local cache file if available."""
        if os.path.exists(PROJECTS_CACHE_FILE):
            try:
                with open(PROJECTS_CACHE_FILE, "r") as f:
                    logger.debug("[GitlabAgent] Loading cached projects from disk")
                    return json.load(f)
            except Exception as e:
                logger.error(f"[GitlabAgent] Error loading cached projects: {e}")
        return {}  # Return empty dictionary if no cache available

    def save_projects_to_disk(self):
        """Saves the current project list to a cache file for faster future loads."""
        try:
            with open(PROJECTS_CACHE_FILE, "w") as f:
                json.dump(self.gitlab_projects, f, indent=4, ensure_ascii=False)
            logger.debug("[GitlabAgent] Projects saved to disk successfully")
        except Exception as e:
            logger.error(f"[GitlabAgent] Error saving projects to disk: {e}")

    # Project Details Caching
    def load_project_details_from_disk(self):
        """Loads GitLab project details from cache."""
        if os.path.exists(PROJECT_DETAILS_CACHE_FILE):
            try:
                with open(PROJECT_DETAILS_CACHE_FILE, "r") as f:
                    logger.debug("[GitlabAgent] Loading cached project details from disk")
                    return json.load(f)
            except Exception as e:
                logger.error(f"[GitlabAgent] Error loading project details: {e}")
        return {}

    def save_project_details_to_disk(self):
        """Saves project details to a cache file."""
        try:
            with open(PROJECT_DETAILS_CACHE_FILE, "w") as f:
                json.dump(self.project_details, f, indent=4, ensure_ascii=False)
            logger.debug("[GitlabAgent] Project details saved to disk successfully")
        except Exception as e:
            logger.error(f"[GitlabAgent] Error saving project details to disk: {e}")

    async def update_projects(self):
        """Asynchronously updates the list of GitLab projects."""
        logger.debug("[GitlabAgent] Starting async project update")
        try:
            projects = {}

            # ✅ FIX: Use normal `for` loop (not `async for`)
            for p in self.client.projects.list(iterator=True):
                projects[p.id] = {
                    "id": p.id,
                    "created": p.created_at,
                    "last_activity_on": p.last_activity_at,
                    "name": p.name,
                    "namespace": p.namespace['name'],
                    "url": p.web_url,
                }

            self.gitlab_projects = projects  # ✅ Update internal state
            self.save_projects_to_disk()  # ✅ Save updated projects to disk
            logger.info("[GitlabAgent] Projects updated successfully")
        except Exception as e:
            logger.error(f"[GitlabAgent] Error updating projects: {e}")

    def update_projects_async(self):
        """Runs the async function in a separate thread to avoid blocking."""
        logger.debug("[GitlabAgent] Starting async project update in background thread")

        def run():
            asyncio.run(self.update_projects())  # ✅ Ensure execution in an event loop

        thread = threading.Thread(target=run, daemon=True)
        thread.start()

    def update_project_details_old (self, projectID: int, force_update=False) -> dict:
        logger.debug(f"[GitlabAgent::update_project_details] entering method with param: {projectID}")

        if projectID in self.project_details and not force_update:
            return self.project_details[projectID]

        project = self.client.projects.get(projectID, statistics=True)
        self.project_details[projectID] = {"cicd_variables": {}, "cicd_fles": {}}
        try:
            for v in project.variables.list(iterator=True):
                self.project_details[projectID]["cicd_variables"][v.key] = v.value
        except Exception as e:
            logger.error(f"[GitlabAgent::update_project_details] error: {e}")
            return {}

        for file_path in self.cicd_file_list:
            try:
                file = self.__get_project_file__(project, file_path)
                if file: self.project_details[projectID]["cicd_fles"][file_path] = file
            except Exception as e:
                logger.error(f"[GitlabAgent::update_project_details] error: {e}")
                pass

        return self.project_details[projectID]

    def get_project_details(self, projectID: int) -> dict:
        if projectID in self.project_details:
            return self.project_details[projectID]
        else:
            return self._fetch_project_details(projectID)

    # Async Updates for Project Details
    async def update_project_details(self):
        """Asynchronously updates details for all projects."""
        logger.debug("[GitlabAgent] Starting async project details update")
        try:
            for project_id in self.gitlab_projects.keys():
                self.project_details[project_id] = self._fetch_project_details(project_id)
            self.save_project_details_to_disk()
            logger.info("[GitlabAgent] Project details updated successfully")
        except Exception as e:
            logger.error(f"[GitlabAgent] Error updating project details: {e}")

    def update_project_details_async(self):
        """Runs the async function in a separate thread to avoid blocking."""
        logger.debug("[GitlabAgent] Starting async project details update in background thread")

        def run():
            asyncio.run(self.update_project_details())

        thread = threading.Thread(target=run, daemon=True)
        thread.start()



    # TODO: implement appropriate check criteria.
    def level_cicd_integration(self, projectID: int) -> float:
        cicd_level_counts = 0
        cicd_total_counts = 3
        project_details = self.get_project_details(projectID)
        if "cicd_fles" not in project_details[projectID]:
            return cicd_level_counts / cicd_total_counts
        for fname in self.cicd_file_list:
            if fname in project_details[projectID]["cicd_fles"]:
                cicd_level_counts += 1
        return cicd_level_counts / cicd_total_counts

    def get_cicd_metrics(self, project_list=[]):
        """Computes the CI/CD integration level for a list of GitLab projects.

        If `project_list` is empty, it computes metrics for all available projects.

        Args:
            project_list (list, optional): List of project IDs to check. Defaults to all projects.

        Returns:
            dict: A dictionary mapping project IDs to their CI/CD integrity levels.

        Example:
            >>> get_cicd_metrics([421, 123])
            {421: 0.67, 123: 1.0}
        """
        logger.debug("[get_cicd_metrics] Entering method")

        # Get all project IDs if no specific list is provided
        if not project_list:
            project_list = list(self.projects.keys())  # ✅ Get all project IDs

        cicd_metrics = {}
        for projectID in project_list:
            try:
                cicd_metrics[projectID] = self.level_cicd_integration(projectID)
            except Exception as e:
                logger.error(f"[get_cicd_metrics] Error processing project {projectID}: {e}")
                cicd_metrics[projectID] = None  # Indicate failure for this project

        return cicd_metrics

    # Fetch Project Details
    def _fetch_project_details(self, projectID: int):
        """Retrieves details for a specific project (runs synchronously)."""
        logger.debug(f"[GitlabAgent::_fetch_project_details] Fetching details for project {projectID}")

        project = self.client.projects.get(projectID, statistics=True)
        details = {"cicd_variables": {}, "cicd_files": {}}
        try:
            for v in project.variables.list(iterator=True):
                details["cicd_variables"][v.key] = v.value
        except Exception as e:
            logger.error(f"[GitlabAgent::_fetch_project_details] Project {projectID} error: {e}")

        for file_path in self.cicd_file_list:
            try:
                file = self._get_project_file(project, file_path)
                if file:
                    details["cicd_files"][file_path] = file
            except Exception as e:
                logger.error(f"[GitlabAgent::_fetch_project_details] error: {e}")

        return details

    def _get_project_file(self, project, file_path):
        branches=["main", "master", "develop"]
        file = None
        for branch in branches:
            try:
                file = project.files.get(file_path=file_path, ref=branch)
            except:
                pass

        if file is None:
            return {}

        return {
            "ref": file.ref,
            "size": file.size,
            "commit_id": file.commit_id,
            "last_commit_id": file.last_commit_id
        }


@tool
def get_projects () -> dict:
    """Retrieves the list of all GitLab projects accessible by SOCIB.

    The function returns a structured list of projects, where each project includes:
    - Project ID (`id`)
    - Name (`name`)
    - Namespace (`namespace`)
    - URL (`url`)
    - Creation date (`created`)
    - Last activity timestamp (`last_activity_on`)

    Returns:
        A dictionary containing the list of projects with their metadata.
    """
    logger.debug("[get_projects] entering method")
    project_data = GitlabAgent.instance().gitlab_projects
    #return json.dumps(project_data, indent=4, ensure_ascii=False)
    return project_data



@tool
def get_project_id (projectNAME: str) -> Optional[int]:
    """Retrieves the unique project ID for a given GitLab project name.

    Args:
        projectNAME (str): The exact name of the project in GitLab.

    Returns:
        int: The corresponding GitLab project ID.
        None: If the project is not found.

    Example:
        >>> get_project_id("ERDDAP")
        421
    """
    logger.debug(f"[get_project_id] entering method with param: {projectNAME}")
    project_list = GitlabAgent.instance().gitlab_projects
    try:
        for k in project_list:
            if project_list[k]["name"].lower() == projectNAME.lower():
                logger.debug(f"[get_project_id] project id {k} for '{projectNAME}'")
                return k
            else:
               logger.debug("[get_project_id] {}".format(project_list[k]["name"]))
    except Exception as e:
        logger.error(f"[get_projects] error: {e}")

    return None

@tool
def get_project_details (projectID: int) -> Optional[dict]:
    """Retrieves detailed information about a specific GitLab project by its project ID.
    """
    logger.debug(f"[update_project_details] entering method with param: {projectID}")
    project_data = GitlabAgent.instance().get_project_details(projectID)
    #return json.dumps(project_data, indent=4, ensure_ascii=False)
    return project_data


A = """

    The returned details include:
    - Project metadata:
        - Project ID (`id`)
        - Name (`name`)
        - Namespace (`namespace`)
        - Creation date (`created`)
        - Last activity timestamp (`last_activity_on`)
        - Project URL (`url`)
    - CI/CD Variables (`cicd_variables`):
        - All configured GitLab CI/CD environment variables
    - CI/CD Configuration Files (`cicd_files`):
        - `.gitlab-ci.yml`
        - `docker-compose.yml`
        - `.gitignore`
        - Includes reference branch, file size, and last commit details.


    Args:
        projectID (int): The unique ID of the GitLab project.

    Returns:
        str: A structured json containing project metadata, CI/CD variables, and file details.
        None: If the project does not exist or encounters an error.

    Example:
        >>> update_project_details(421)
        {
            "id": 421,
            "name": "ERDDAP",
            "namespace": "SOCIB",
            "created": "2023-05-10T14:30:00Z",
            "last_activity_on": "2024-02-05T10:15:00Z",
            "url": "https://gitlab.example.com/socib/erddap",
            "cicd_variables": {"DEPENV_ERDDAP_PORT": "9000", ...},
            "cicd_files": {".gitlab-ci.yml": {"ref": "develop", "size": 4869, "commit_id": "..."}}
        }
"""

@tool
def level_cicd_integration(projectID: int) -> Optional[int]:
    """Calculates the level of CI/CD integration for a given GitLab project.

    The integration level is determined by the presence of key CI/CD components:
    - `.gitlab-ci.yml`
    - `docker-compose.yml`
    - `.gitignore`

    The score is calculated as:
        (Number of available CI/CD files) / (Total required CI/CD files)
    - `0.0`: No CI/CD setup.
    - `1.0`: Fully integrated into CI/CD.

    Args:
        projectID (int): The unique ID of the GitLab project.

    Returns:
        float: A score between 0.0 and 1.0 representing the CI/CD integration level.
        None: If the project does not exist.

    Example:
        >>> level_cicd_integration(421)
        0.67  # (2/3 files present)
    """

    logger.debug(f"[level_cicd_integration] entering method with param: {projectID}")
    return GitlabAgent.instance().level_cicd_integration(projectID)

@tool
def get_cicd_metrics(project_list: list = []) -> dict:
    """Computes the CI/CD integration level for a list of GitLab projects or all if project_list is empty
    """
    logger.debug("[get_cicd_metrics] Entering method")

    # Get all project IDs if no specific list is provided
    if not project_list:
        project_list = list(GitlabAgent.instance().gitlab_projects.keys())  # ✅ Get all project IDs

    cicd_metrics = {}
    for projectID in project_list:
        try:
            cicd_metrics[projectID] = GitlabAgent.instance().level_cicd_integration(projectID)
        except Exception as e:
            logger.error(f"[get_cicd_metrics] Error processing project {projectID}: {e}")
            cicd_metrics[projectID] = None  # Indicate failure for this project

    #return json.dumps(cicd_metrics, indent=4, ensure_ascii=False)  # ✅ Return JSON string
    return get_cicd_metrics

B = """Computes the CI/CD integration level for a list of GitLab projects.

    If `project_list` is empty, it computes metrics for all available projects.

    The integration level is determined by the presence of key CI/CD components:
    - `.gitlab-ci.yml`
    - `docker-compose.yml`
    - `.gitignore`

    The score is calculated as:
        (Number of available CI/CD files) / (Total required CI/CD files)
    - `0.0`: No CI/CD setup.
    - `1.0`: Fully integrated into CI/CD.

    Args:
        project_list (list, optional): List of project IDs to check. Defaults to all projects.

    Returns:
        str: A JSON-formatted string containing a dictionary mapping project IDs to their CI/CD integrity levels.

    Example Usage:
        >>> get_cicd_metrics([421, 123])
        '{"421": 0.67, "123": 1.0}'

        >>> get_cicd_metrics([])
        '{"421": 0.67, "123": 1.0, "789": 0.33, "555": null}'
    """

# Main Workflow
if __name__ == "__main__":
    agent = GitlabAgent.instance()
    agent.start_llm()
    agent.connect_streaming()
    agent.run_agent(use_memory=False)