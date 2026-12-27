"""Génère performance/test.jmx : le plan JMeter demandé par le TP (partie 5).

20 utilisateurs, montée en 5 s, 10 boucles, POST /predict, assertion HTTP 200,
Summary Report et Aggregate Report. Chaque valeur se change avec -Jnom=valeur.
Le corps de la requête est aussi écrit dans performance/payload.json : JMeter et
les smoke tests d'Azure envoient donc exactement la même requête.
"""

from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
DATASET = HERE.parent / "data" / "dataset"

SAVE_CONFIG = (
    "<objProp><name>saveConfig</name><value class='SampleSaveConfiguration'>"
    "<time>true</time><latency>true</latency><timestamp>true</timestamp>"
    "<success>true</success><label>true</label><code>true</code>"
    "<message>true</message><threadName>true</threadName></value></objProp>"
)


def payload(offer_id: str = "O001") -> dict:
    """Première offre du jeu de démonstration et premier profil du même métier."""
    offers = json.loads((DATASET / "offers.json").read_text(encoding="utf-8"))
    seekers = json.loads((DATASET / "seekers.json").read_text(encoding="utf-8"))
    offer = next(o for o in offers if o["id"] == offer_id)
    seeker = next(s for s in seekers if s["metier"] == offer["metier"])
    return {"offer": offer, "seeker": seeker}


def listener(gui: str, name: str) -> str:
    """Rapport JMeter (visible dans l'interface graphique)."""
    return (
        f'<ResultCollector guiclass="{gui}" testclass="ResultCollector" '
        f'testname="{name}" enabled="true">'
        '<boolProp name="ResultCollector.error_logging">false</boolProp>'
        f'{SAVE_CONFIG}<stringProp name="filename"></stringProp>'
        "</ResultCollector>\n<hashTree/>\n"
    )


def header(name: str, value: str) -> str:
    """Une ligne du HTTP Header Manager."""
    return (
        '<elementProp name="" elementType="Header">'
        f'<stringProp name="Header.name">{name}</stringProp>'
        f'<stringProp name="Header.value">{value}</stringProp></elementProp>'
    )


def build_plan(body: str) -> str:
    """Plan complet au format JMeter 5.6.3."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<jmeterTestPlan version="1.2" properties="5.0" jmeter="5.6.3">
<hashTree>
<TestPlan guiclass="TestPlanGui" testclass="TestPlan" \
testname="ANAPEC e-matching - validation des performances" enabled="true">
<boolProp name="TestPlan.functional_mode">false</boolProp>
<boolProp name="TestPlan.serialize_threadgroups">false</boolProp>
<elementProp name="TestPlan.user_defined_variables" elementType="Arguments" \
guiclass="ArgumentsPanel" testclass="Arguments" testname="Variables" enabled="true">
<collectionProp name="Arguments.arguments"/></elementProp>
</TestPlan>
<hashTree>
<ThreadGroup guiclass="ThreadGroupGui" testclass="ThreadGroup" \
testname="Conseillers virtuels" enabled="true">
<stringProp name="ThreadGroup.on_sample_error">continue</stringProp>
<elementProp name="ThreadGroup.main_controller" elementType="LoopController" \
guiclass="LoopControlPanel" testclass="LoopController" testname="Boucle" \
enabled="true">
<boolProp name="LoopController.continue_forever">false</boolProp>
<stringProp name="LoopController.loops">${{__P(loops,10)}}</stringProp>
</elementProp>
<stringProp name="ThreadGroup.num_threads">${{__P(users,20)}}</stringProp>
<stringProp name="ThreadGroup.ramp_time">${{__P(ramp,5)}}</stringProp>
<boolProp name="ThreadGroup.scheduler">false</boolProp>
<boolProp name="ThreadGroup.same_user_on_next_iteration">true</boolProp>
</ThreadGroup>
<hashTree>
<HeaderManager guiclass="HeaderPanel" testclass="HeaderManager" \
testname="HTTP Header Manager" enabled="true">
<collectionProp name="HeaderManager.headers">
{header("Content-Type", "application/json")}
{header("X-API-Key", "${__P(apikey,dev-reader)}")}
</collectionProp>
</HeaderManager>
<hashTree/>
<HTTPSamplerProxy guiclass="HttpTestSampleGui" testclass="HTTPSamplerProxy" \
testname="POST /predict" enabled="true">
<boolProp name="HTTPSampler.postBodyRaw">true</boolProp>
<elementProp name="HTTPsampler.Arguments" elementType="Arguments">
<collectionProp name="Arguments.arguments">
<elementProp name="" elementType="HTTPArgument">
<boolProp name="HTTPArgument.always_encode">false</boolProp>
<stringProp name="Argument.value">{escape(body)}</stringProp>
<stringProp name="Argument.metadata">=</stringProp>
</elementProp>
</collectionProp>
</elementProp>
<stringProp name="HTTPSampler.domain">${{__P(host,127.0.0.1)}}</stringProp>
<stringProp name="HTTPSampler.port">${{__P(port,8000)}}</stringProp>
<stringProp name="HTTPSampler.protocol">${{__P(protocol,http)}}</stringProp>
<stringProp name="HTTPSampler.contentEncoding">UTF-8</stringProp>
<stringProp name="HTTPSampler.path">/predict</stringProp>
<stringProp name="HTTPSampler.method">POST</stringProp>
<boolProp name="HTTPSampler.follow_redirects">true</boolProp>
<boolProp name="HTTPSampler.use_keepalive">true</boolProp>
</HTTPSamplerProxy>
<hashTree>
<ResponseAssertion guiclass="AssertionGui" testclass="ResponseAssertion" \
testname="Response Assertion (HTTP 200)" enabled="true">
<collectionProp name="Asserion.test_strings">
<stringProp name="49586">200</stringProp>
</collectionProp>
<stringProp name="Assertion.test_field">Assertion.response_code</stringProp>
<boolProp name="Assertion.assume_success">false</boolProp>
<intProp name="Assertion.test_type">8</intProp>
</ResponseAssertion>
<hashTree/>
</hashTree>
{listener("SummaryReport", "Summary Report")}\
{listener("StatVisualizer", "Aggregate Report")}\
</hashTree>
</hashTree>
</hashTree>
</jmeterTestPlan>
"""


def main() -> None:
    """Écrit le plan et le corps de requête."""
    body = json.dumps(payload(), ensure_ascii=False, indent=2)
    (HERE / "payload.json").write_text(body + "\n", encoding="utf-8")
    (HERE / "test.jmx").write_text(build_plan(body), encoding="utf-8")
    print("écrits : performance/payload.json, performance/test.jmx")


if __name__ == "__main__":
    main()
