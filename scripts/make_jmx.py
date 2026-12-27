"""Génère les plans de test Apache JMeter (.jmx) du dossier loadtest/.

Trois plans, tous paramétrables en ligne de commande avec -Jnom=valeur :
- smoke.jmx  : 1 utilisateur, vérifie que chaque route répond (assertions).
- charge.jmx : montée progressive ; sert aux scénarios charge et stress
               (-Jusers, -Jramp, -Jduration).
- pic.jmx    : palier stable puis pic brutal d'utilisateurs.

Les plans lisent loadtest/offer_ids.csv et loadtest/seeker_ids.csv.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from xml.sax.saxutils import escape

HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n'
PLAN_OPEN = (
    '<jmeterTestPlan version="1.2" properties="5.0" jmeter="5.6.3">\n<hashTree>\n'
)
PLAN_CLOSE = "</hashTree>\n</jmeterTestPlan>\n"


def prop(kind: str, name: str, value: object) -> str:
    """Propriété JMeter typée (stringProp, boolProp, intProp)."""
    return f'<{kind} name="{name}">{escape(str(value))}</{kind}>'


def test_plan(name: str, comment: str) -> str:
    """Élément TestPlan avec variables utilisateur vides."""
    return (
        f'<TestPlan guiclass="TestPlanGui" testclass="TestPlan" '
        f'testname="{escape(name)}" enabled="true">\n'
        + prop("stringProp", "TestPlan.comments", comment)
        + prop("boolProp", "TestPlan.functional_mode", "false")
        + prop("boolProp", "TestPlan.serialize_threadgroups", "false")
        + '<elementProp name="TestPlan.user_defined_variables" elementType="Arguments" '
        'guiclass="ArgumentsPanel" testclass="Arguments" testname="Variables" '
        'enabled="true"><collectionProp name="Arguments.arguments"/></elementProp>\n'
        + prop("stringProp", "TestPlan.user_define_classpath", "")
        + "</TestPlan>\n<hashTree>\n"
    )


def thread_group(
    name: str, users: str, ramp: str, duration: str, delay: str = ""
) -> str:
    """Groupe de threads avec planificateur (durée fixe, départ différé possible)."""
    return (
        f'<ThreadGroup guiclass="ThreadGroupGui" testclass="ThreadGroup" '
        f'testname="{escape(name)}" enabled="true">\n'
        + prop("stringProp", "ThreadGroup.on_sample_error", "continue")
        + '<elementProp name="ThreadGroup.main_controller" '
        'elementType="LoopController" guiclass="LoopControlPanel" '
        'testclass="LoopController" '
        'testname="Boucle" enabled="true">'
        + prop("boolProp", "LoopController.continue_forever", "false")
        + prop("intProp", "LoopController.loops", -1)
        + "</elementProp>\n"
        + prop("stringProp", "ThreadGroup.num_threads", users)
        + prop("stringProp", "ThreadGroup.ramp_time", ramp)
        + prop("boolProp", "ThreadGroup.scheduler", "true")
        + prop("stringProp", "ThreadGroup.duration", duration)
        + prop("stringProp", "ThreadGroup.delay", delay)
        + prop("boolProp", "ThreadGroup.same_user_on_next_iteration", "true")
        + "</ThreadGroup>\n<hashTree>\n"
    )


def header_manager() -> str:
    """En-têtes communs : clé d'API paramétrable et JSON."""
    headers = (
        ("X-API-Key", "${__P(apikey,dev-reader)}"),
        ("Accept", "application/json"),
    )
    items = "".join(
        '<elementProp name="" elementType="Header">'
        + prop("stringProp", "Header.name", n)
        + prop("stringProp", "Header.value", v)
        + "</elementProp>"
        for n, v in headers
    )
    return (
        '<HeaderManager guiclass="HeaderPanel" testclass="HeaderManager" '
        'testname="En-têtes HTTP" enabled="true">'
        f'<collectionProp name="HeaderManager.headers">{items}</collectionProp>'
        "</HeaderManager>\n<hashTree/>\n"
    )


def csv_data(name: str, filename: str, variable: str) -> str:
    """CSV Data Set : une valeur par itération, en boucle."""
    return (
        f'<CSVDataSet guiclass="TestBeanGUI" testclass="CSVDataSet" '
        f'testname="{escape(name)}" enabled="true">'
        + prop("stringProp", "delimiter", ",")
        + prop("stringProp", "fileEncoding", "UTF-8")
        + prop("stringProp", "filename", filename)
        + prop("boolProp", "ignoreFirstLine", "true")
        + prop("boolProp", "quotedData", "false")
        + prop("boolProp", "recycle", "true")
        + prop("stringProp", "shareMode", "shareMode.all")
        + prop("boolProp", "stopThread", "false")
        + prop("stringProp", "variableNames", variable)
        + "</CSVDataSet>\n<hashTree/>\n"
    )


def timer(think_ms: str) -> str:
    """Temps de réflexion aléatoire entre deux requêtes d'un utilisateur."""
    return (
        '<UniformRandomTimer guiclass="UniformRandomTimerGui" '
        'testclass="UniformRandomTimer" testname="Temps de réflexion" enabled="true">'
        + prop("stringProp", "ConstantTimer.delay", think_ms)
        + prop("stringProp", "RandomTimer.range", "200")
        + "</UniformRandomTimer>\n<hashTree/>\n"
    )


def sampler(name: str, path: str, params: dict[str, str] | None = None) -> str:
    """Requête HTTP GET suivie d'une assertion sur le code 200."""
    args = "".join(
        f'<elementProp name="{k}" elementType="HTTPArgument">'
        + prop("boolProp", "HTTPArgument.always_encode", "false")
        + prop("stringProp", "Argument.value", v)
        + prop("stringProp", "Argument.metadata", "=")
        + prop("boolProp", "HTTPArgument.use_equals", "true")
        + prop("stringProp", "Argument.name", k)
        + "</elementProp>"
        for k, v in (params or {}).items()
    )
    return (
        f'<HTTPSamplerProxy guiclass="HttpTestSampleGui" '
        f'testclass="HTTPSamplerProxy" testname="{escape(name)}" enabled="true">\n'
        '<elementProp name="HTTPsampler.Arguments" elementType="Arguments" '
        'guiclass="HTTPArgumentsPanel" testclass="Arguments" testname="Paramètres" '
        f'enabled="true"><collectionProp name="Arguments.arguments">{args}'
        "</collectionProp></elementProp>\n"
        + prop("stringProp", "HTTPSampler.domain", "${__P(host,localhost)}")
        + prop("stringProp", "HTTPSampler.port", "${__P(port,8000)}")
        + prop("stringProp", "HTTPSampler.protocol", "http")
        + prop("stringProp", "HTTPSampler.path", path)
        + prop("stringProp", "HTTPSampler.method", "GET")
        + prop("boolProp", "HTTPSampler.follow_redirects", "true")
        + prop("boolProp", "HTTPSampler.use_keepalive", "true")
        + "</HTTPSamplerProxy>\n<hashTree>\n"
        '<ResponseAssertion guiclass="AssertionGui" testclass="ResponseAssertion" '
        'testname="Code 200" enabled="true">'
        '<collectionProp name="Asserion.test_strings"><stringProp name="49586">200'
        "</stringProp></collectionProp>"
        + prop("stringProp", "Assertion.test_field", "Assertion.response_code")
        + prop("boolProp", "Assertion.assume_success", "false")
        + prop("intProp", "Assertion.test_type", 8)
        + "</ResponseAssertion>\n<hashTree/>\n</hashTree>\n"
    )


def scenario_body(think_ms: str) -> str:
    """Parcours d'un conseiller : santé, classement d'une offre, offres d'un profil."""
    return (
        header_manager()
        + csv_data("Offres", "offer_ids.csv", "offer_id")
        + csv_data("Profils", "seeker_ids.csv", "seeker_id")
        + sampler("GET /health", "/health")
        + sampler(
            "GET /offers/{id}/matches", "/offers/${offer_id}/matches", {"k": "10"}
        )
        + sampler(
            "GET /seekers/{id}/matches", "/seekers/${seeker_id}/matches", {"k": "5"}
        )
        + timer(think_ms)
    )


def plan(name: str, comment: str, groups: list[str]) -> str:
    """Assemble un plan complet à partir de groupes de threads déjà rendus."""
    body = "".join(
        g + scenario_body("${__P(think,100)}") + "</hashTree>\n" for g in groups
    )
    return (
        HEADER
        + PLAN_OPEN
        + test_plan(name, comment)
        + body
        + "</hashTree>\n"
        + PLAN_CLOSE
    )


def build_plans() -> dict[str, str]:
    """Les trois plans, indexés par nom de fichier."""
    return {
        "smoke.jmx": plan(
            "Smoke test e-matching",
            "1 utilisateur, 30 s : toutes les routes répondent 200.",
            [thread_group("Smoke", "1", "1", "${__P(duration,30)}")],
        ),
        "charge.jmx": plan(
            "Charge et stress e-matching",
            "Paramètres : -Jusers -Jramp -Jduration -Jthink -Jhost -Jport -Japikey.",
            [
                thread_group(
                    "Utilisateurs",
                    "${__P(users,50)}",
                    "${__P(ramp,30)}",
                    "${__P(duration,120)}",
                )
            ],
        ),
        "pic.jmx": plan(
            "Pic de charge e-matching",
            "Palier stable puis pic : -Jbase -Jpeak -Jpeak_delay -Jduration.",
            [
                thread_group(
                    "Palier stable", "${__P(base,20)}", "10", "${__P(duration,120)}"
                ),
                thread_group(
                    "Pic",
                    "${__P(peak,200)}",
                    "5",
                    "${__P(peak_duration,30)}",
                    "${__P(peak_delay,40)}",
                ),
            ],
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("loadtest"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for filename, xml in build_plans().items():
        (args.out / filename).write_text(xml, encoding="utf-8")
        print(f"écrit : {args.out / filename}")


if __name__ == "__main__":
    main()
