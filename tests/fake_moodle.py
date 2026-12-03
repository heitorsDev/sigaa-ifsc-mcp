"""Moodle falso via httpx.MockTransport.

Responde às funções de web service com o formato do Moodle 4.5 e registra
cada chamada, para os testes conferirem o que seria enviado (inclusive nas
ações de escrita, que aqui nunca saem da máquina).
"""

from __future__ import annotations

import json
import time
from urllib.parse import parse_qsl

import httpx

TOKEN = "token-de-teste"
NOW = int(time.time())
DAY = 86400

COURSES = [
    {
        "id": 1146,
        "shortname": "ALG22402 - ÁLGEBRA LINEAR",
        "fullname": "ÁLGEBRA LINEAR (2026.2)",
        "idnumber": "COMPONENTE57001",
        "coursecategory": "Engenharia",
        "hasprogress": True,
        "progress": 40,
        "startdate": NOW - 90 * DAY,
        "enddate": NOW + 30 * DAY,
    },
    {
        "id": 1191,
        "shortname": "CAB22402 - CÁLCULO II",
        "fullname": "CÁLCULO II (2026.2)",
        "idnumber": "COMPONENTE57443",
        "coursecategory": "Engenharia",
        "hasprogress": False,
        "startdate": NOW - 90 * DAY,
        "enddate": NOW + 30 * DAY,
    },
]

CONTENTS = [
    {
        "id": 1,
        "name": "Unidade 1",
        "summary": '<p>Veja <a href="https://youtu.be/abc">a aula</a></p>',
        "modules": [
            {
                "id": 501,
                "name": "Lista 1",
                "modname": "resource",
                "contents": [
                    {
                        "type": "file",
                        "filename": "lista1.pdf",
                        "filepath": "/",
                        "filesize": 1234,
                        "fileurl": "https://moodle.test/webservice/pluginfile.php/1/mod_resource/content/1/lista1.pdf",
                        "timemodified": NOW,
                    }
                ],
            },
            {
                "id": 502,
                "name": "Vídeos da unidade",
                "modname": "page",
                "description": "",
                "contents": [{"type": "file", "filename": "index.html", "fileurl": "https://moodle.test/x"}],
            },
            {"id": 503, "name": "Avisos", "modname": "forum"},
        ],
    }
]

ASSIGNMENT = {
    "id": 77,
    "cmid": 504,
    "name": "Trabalho 1",
    "intro": "<p>Resolva a lista.</p>",
    "allowsubmissionsfromdate": NOW - 5 * DAY,
    "duedate": NOW + 5 * DAY,
    "cutoffdate": NOW + 7 * DAY,
    "submissiondrafts": 1,
    "requiresubmissionstatement": 1,
    "submissionstatement": "<p>Este trabalho é meu.</p>",
    "teamsubmission": 0,
    "introattachments": [],
    "configs": [
        {"plugin": "file", "subtype": "assignsubmission", "name": "enabled", "value": "1"},
        {"plugin": "file", "subtype": "assignsubmission", "name": "maxfilesubmissions", "value": "1"},
        {"plugin": "file", "subtype": "assignsubmission", "name": "maxsubmissionsizebytes", "value": "1000"},
        {"plugin": "file", "subtype": "assignsubmission", "name": "filetypeslist", "value": ".pdf"},
        {"plugin": "onlinetext", "subtype": "assignsubmission", "name": "enabled", "value": "0"},
    ],
}


def _ws(function: str, params: dict) -> object:
    if function == "core_webservice_get_site_info":
        return {"userid": 42, "fullname": "Fulana de Tal", "siteurl": "https://moodle.test", "release": "4.5.3",
                "functions": [{"name": f"f{i}", "version": "1"} for i in range(500)]}
    if function == "core_completion_get_activities_completion_status":
        return {"statuses": [{"cmid": 501, "modname": "resource", "state": 1, "timecompleted": NOW},
                             {"cmid": 502, "modname": "page", "state": 0, "timecompleted": 0}]}
    if function == "gradereport_user_get_grade_items":
        return {"usergrades": [{"gradeitems": [
            {"itemname": "AA1", "itemtype": "manual", "gradeformatted": "3", "rangeformatted": "0&ndash;10",
             "weightformatted": "25,00 %", "averageformatted": "-"}]}]}
    if function == "core_course_get_enrolled_courses_by_timeline_classification":
        return {"courses": COURSES, "nextoffset": 0}
    if function == "core_course_get_contents":
        return CONTENTS if params.get("courseid") == "1146" else []
    if function == "mod_page_get_pages_by_courses":
        return {"pages": [{"coursemodule": 502, "content": '<iframe src="https://www.youtube.com/embed/xyz"></iframe>'}]}
    if function in ("mod_folder_get_folders_by_courses", "mod_url_get_urls_by_courses"):
        return {"folders": [], "urls": []}
    if function == "core_calendar_get_action_events_by_timesort":
        return {
            "events": [
                {
                    "name": "Trabalho 1 está para ser entregue",
                    "timesort": NOW + 5 * DAY,
                    "modulename": "assign",
                    "course": {"fullname": "ÁLGEBRA LINEAR (2026.2)"},
                    "action": {"name": "Adicionar envio"},
                    "overdue": False,
                    "url": "https://moodle.test/mod/assign/view.php?id=504",
                }
            ]
        }
    if function == "mod_assign_get_assignments":
        return {"courses": [{"id": 1146, "assignments": [ASSIGNMENT]}]} if params.get("courseids[0]") == "1146" else {"courses": []}
    if function == "mod_assign_get_submission_status":
        return {"lastattempt": {"submission": {"status": "new", "plugins": []}, "canedit": True, "cansubmit": True}}
    if function == "core_files_get_unused_draft_itemid":
        return {"itemid": 999}
    if function in ("mod_assign_save_submission", "mod_assign_submit_for_grading"):
        return []
    return {"exception": "moodle_exception", "errorcode": "invalidrecord", "message": f"{function} não simulada"}


class FakeMoodle:
    def __init__(self, url: str = "https://moodle.test") -> None:
        self.url = url
        self.calls: list[tuple[str, dict]] = []
        self.uploads: list[tuple[str, int]] = []
        self.transport = httpx.MockTransport(self._handle)

    def names(self) -> list[str]:
        return [name for name, _ in self.calls]

    def _handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/webservice/rest/server.php":
            params = dict(parse_qsl(request.content.decode()))
            if params.get("wstoken") != TOKEN:
                return httpx.Response(200, json={"exception": "x", "errorcode": "invalidtoken", "message": "Token inválido"})
            function = params.pop("wsfunction")
            self.calls.append((function, params))
            return httpx.Response(200, json=_ws(function, params))
        if path == "/webservice/upload.php":
            body = request.content
            self.uploads.append((request.headers.get("content-type", ""), len(body)))
            return httpx.Response(200, json=[{"itemid": 555, "filename": "x"}])
        if path == "/login/token.php":
            params = dict(parse_qsl(request.content.decode()))
            if params.get("password") == "certa":
                return httpx.Response(200, json={"token": TOKEN})
            return httpx.Response(200, json={"error": "Nome de usuário ou senha errados.", "errorcode": "invalidlogin"})
        if "pluginfile.php" in path:
            if request.url.params.get("token") != TOKEN:
                return httpx.Response(200, json={"error": "token", "errorcode": "invalidtoken"})
            return httpx.Response(200, content=b"%PDF-1.4 falso", headers={"content-type": "application/pdf"})
        return httpx.Response(404)

    def install(self, moodle_client) -> None:
        """Faz um MoodleClient usar este servidor falso."""
        moodle_client._http = httpx.AsyncClient(base_url=self.url, transport=self.transport)
        moodle_client.url = self.url
        moodle_client.token = TOKEN
        moodle_client._site = None
