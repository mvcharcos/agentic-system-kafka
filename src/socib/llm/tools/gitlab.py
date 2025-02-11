#!/usr/bin/env python3 
# -*- coding: utf-8 -*-

import json
import logging
import os

import gitlab

from pydantic import BaseModel, Field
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
        #gl.enable_debug()

        self.my_users = None
        self.my_projects = None

    @property
    def users (self):
        try:
            if self.my_users is None:
                self.my_users = {}
                for u in self.client.users.list(all=True):
                    self.my_users[u.id] = {
                        "id": u.id,
                        "email": u.email,
                        "last_activity_on": u.last_activity_on,
                        "name": u.name,
                        "active": (u.state == "active"),
                        "username": u.username
                    }
        except Exception as e:
            logging.error(f"[GitlabTool::users] error: {e}")
            self.my_users = None

        return self.my_users 
    
    @property
    def projects (self):
        try:
            if self.my_projects is None:
                self.my_projects = {}
                for p in self.client.projects.list(iterator=True):
                    logging.debug(p)
                    self.my_projects[p.id] = {
                        "id": p.id,
                        "created": p.created_at,
                        "creator": self.users[p.creator_id]["name"],
                        "last_activity_on": p.last_activity_at,
                        "name": p.name,
                        "namespace": p.namespace['name'],
                        "url": p.web_url,
                    }
        except Exception as e:
            logging.error(f"[GitlabTool::projects] error: {e}")
            self.my_projects = None

        return self.my_projects 



@tool
def get_projects () -> str:
    """Return the list of projects in GitLab for SOCIB."""
    logging.debug("[get_projects] entering method")

    PROJECTS = GitlabTool.instance().projects
    return PROJECTS

@tool
def get_project_id (projectNAME) -> int:
    """Return the project id for a project name in GitLab for SOCIB."""
    logging.debug("[get_project_id] entering method")

    try:
        projects = GitlabTool.instance().projects.list(iterator=True)
        for project in projects:
            if project.name == projectNAME: return project.id
    except Exception as e:
        logging.error(f"[get_projects] error: {e}")

    return None

@tool
def get_project_details (projectID: int) -> str:
    """Returns the details of the project in GitLab by project id, including metadata such as: 
        name, owner, last update, programming language used, CI/CD variables, 
        content of the .gitlab-ci.yml file, 
        associated web domain, host and destination port.
    Information is returned in JSON format"""
    
    logging.debug("[get_project_details] entering method")

    data = {}

    try:
        project = GitlabTool.instance().projects.get(projectID, statistics=True)
        logging.debug(f"[get_project_details] stats project {projectID}: {project.statistics}")

        for variable in project.variables.list(iterator=True):
            data.append(
                {
                    #"projectID": projectID,
                    #"projectNAME": projectNAME,
                    "variable": variable.key, 
                    "value": variable.value
                }
            )
    except Exception as e:
        logging.error(f"[get_project_details] error: {e}")

    return json.dumps(data, indent=4)