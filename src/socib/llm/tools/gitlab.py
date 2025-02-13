#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import logging
import os
from typing import Optional
import gitlab
from langchain_core.tools import tool

from socib.llm.annotations import singleton

@singleton
class GitlabTool (object):
    """
    TODO doc
    """

    def __init__(self):
        logging.debug("[GitlabTool] entering method")
        self.url = os.environ.get("GITLAB_URL", default="CREATE_ENV_VAR_GITLAB_URL")
        self.private_token = os.environ.get("GITLAB_API_TOKEN", default="CREATE_ENV_VAR_GITLAB_API_TOKEN")  
        self.client = gitlab.Gitlab(url=self.url, private_token=self.private_token)
        self.client.auth()

        self.cicd_file_list = [".gitlab-ci.yml", "docker-compose.yml", ".gitignore"]
        self.gitlab_users = {}
        self.gitlab_projects = {}
        self.project_details = {}

    @property
    def users (self):
        try:
            if self.gitlab_users is None:
                self.gitlab_users = {}
                for u in self.client.users.list(all=True):
                    self.gitlab_users[u.id] = {
                        "id": u.id,
                        "email": u.email,
                        "last_activity_on": u.last_activity_on,
                        "name": u.name,
                        "active": (u.state == "active"),
                        "username": u.username
                    }
        except Exception as e:
            logging.error(f"[GitlabTool::users] error: {e}")

        return self.gitlab_users
    
    @property
    def projects (self, force_update=False):
        try:
            if not self.gitlab_projects or force_update:
                self.gitlab_projects = {}
                for p in self.client.projects.list(iterator=True):
                    self.gitlab_projects[p.id] = {
                        "id": p.id,
                        "created": p.created_at,
                        #"creator": self.gitlab_users[p.creator_id]["name"],
                        "last_activity_on": p.last_activity_at,
                        "name": p.name,
                        "namespace": p.namespace['name'],
                        "url": p.web_url,
                    }
        except Exception as e:
            logging.error(f"[GitlabTool::projects] error: {e}")
            self.gitlab_projects = {}

        return self.gitlab_projects

    def get_project_details (self, projectID: int, force_update=False) -> dict:
        logging.debug(f"[GitlabTool::get_project_details] entering method with param: {projectID}")


        if projectID in self.project_details and not force_update:
            return self.project_details[projectID]

        project = self.client.projects.get(projectID, statistics=True)
        logging.debug(f"[GitlabTool::get_project_details] stats project {projectID}: {project.statistics}")
        self.project_details[projectID] = {"cicd_variables": {}, "cicd_fles": {}}
        try:
            for v in project.variables.list(iterator=True):
                self.project_details[projectID]["cicd_variables"][v.key] = v.value
        except Exception as e:
            logging.error(f"[GitlabTool::get_project_details] error: {e}")
            return {}

        for file_path in self.cicd_file_list:
            try:
                file = self.__get_project_file__(project, file_path)
                if file: self.project_details[projectID]["cicd_fles"][file_path] = file
            except Exception as e:
                logging.error(f"[GitlabTool::get_project_details] error: {e}")
                pass

        return self.project_details[projectID]

    # TODO: implement appropriate check criteria.
    def level_cicd_integration(self, projectID: int) -> float:
        cicd_level_counts = 0
        cicd_total_counts = 3
        self.get_project_details(projectID)
        if projectID in self.project_details:
            return cicd_level_counts / cicd_total_counts
        for fname in self.cicd_file_list:
            if fname not in self.project_details[projectID]:
                cicd_level_counts += 1
        return cicd_level_counts / cicd_total_counts

    def __get_project_file__(self, project, file_path):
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
def get_projects () -> str:
    """Return the list of projects in GitLab for SOCIB."""
    logging.debug("[get_projects] entering method")

    PROJECTS = GitlabTool.instance().projects
    return PROJECTS

@tool
def get_project_id (projectNAME: str) -> Optional[int]:
    """Return the project id for a project name in GitLab for SOCIB."""
    logging.debug(f"[get_project_id] entering method with param: {projectNAME}")

    try:
        for k in GitlabTool.instance().projects:
            if GitlabTool.instance().projects[k]["name"] == projectNAME:
                logging.debug(f"[get_project_id] project id {k} for '{projectNAME}'") 
                return k
            else:
               logging.debug("[get_project_id] {}".format(GitlabTool.instance().projects[k]["name"]))
    except Exception as e:
        logging.error(f"[get_projects] error: {e}")

    return {}

@tool
def get_project_details (projectID: int) -> Optional[dict]:
    """Returns the details of the project in GitLab by project id, including metadata such as: 
        name, owner, last update, programming language used, CI/CD variables, 
        content of the .gitlab-ci.yml file, 
        associated web domain, host and destination port.
    Information is returned in JSON format"""
    
    logging.debug(f"[get_project_details] entering method with param: {projectID}")
    return GitlabTool.instance().get_project_details(projectID)


@tool
def level_cicd_integration(projectID: int) -> Optional[int]:
    """Returns the degree of integration into the CI/CD pipeline
    Information is returned in JSON format"""

    logging.debug(f"[get_project_details] entering method with param: {projectID}")
    return GitlabTool.instance().level_cicd_integration(projectID)