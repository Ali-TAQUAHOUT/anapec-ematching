# دليل تطبيق الـTP intégrateur على مشروع ANAPEC e-matching

هذا الدليل يشرح ما عليك فعله أنت، بالترتيب. الكود جاهز ومختبر محليًا. الباقي يحتاج حساباتك (GitHub وSonarQube Cloud وAzure).

**الفكرة العامة:** عند كل `git push` على `main`، يعمل GitHub Actions هذه المراحل بالترتيب، وإذا فشلت واحدة لا يتم النشر:

`quality + tests` ثم `sonarqube` ثم `training` ثم `performance` ثم `deploy`

---

## 0. التجربة على جهازك (بدون أي حساب)

فك ضغط المشروع في مجلد **جديد** حتى تبقى نسختك القديمة. تحتاج Python 3.11 أو أحدث.

```bash
cd anapec-ematching
python3 -m venv .venv && source .venv/bin/activate
make install
make ci        # ruff + black + pytest + MLflow
make run       # Terminal 1
make seed      # Terminal 2
make predict   # Terminal 2
```

إذا كان المنفذ 8000 مشغولًا: `make run PORT=8001` ثم `make seed PORT=8001`.

تشغيل JMeter (لديك النسخة 5.6.3 في Downloads، وتحتاج Java):

```bash
make jmeter JMETER=~/Downloads/apache-jmeter-5.6.3/bin/jmeter
open jmeter-report/index.html
```

**لقطات الشاشة:** نتيجة `make ci`، وصفحة `/docs`، وواجهة MLflow (`make mlflow-ui`)، وتقرير JMeter.

## 1. إنشاء مستودع GitHub

أنشئ مستودعًا فارغًا باسم `anapec-ematching`. **لا ترفع الكود الآن**: أضف الـsecrets أولًا (الخطوات 2 إلى 4)، وإلا سيفشل أول تشغيل عند SonarQube.

## 2. SonarQube Cloud

خادم SonarQube على `localhost:9000` لا يستطيع GitHub الوصول إليه، لذلك نستعمل SonarQube Cloud.

1. ادخل إلى <https://sonarcloud.io> بحساب GitHub، واختر الخطة المجانية.
2. أضف المستودع `anapec-ematching`.
3. في إعدادات المشروع، **أوقف Automatic Analysis**. إذا بقي مفعّلًا سيتعارض مع تحليل GitHub Actions ويفشل.
4. أنشئ token من حسابك (Security).
5. في الملف `sonar-project.properties`: ضع `sonar.projectKey` الذي يعطيك إياه الموقع، وأزل علامة `#` من سطر `sonar.organization` وضع مفتاح منظمتك.

في GitHub، من `Settings > Secrets and variables > Actions`، أضف:

| Secret | القيمة |
|---|---|
| `SONAR_TOKEN` | الـtoken |
| `SONAR_HOST_URL` | `https://sonarcloud.io` |

## 3. Azure

فعّل Azure for Students: <https://azure.microsoft.com/free/students/>، ثم افتح Cloud Shell (Bash) من أعلى <https://portal.azure.com>.

عدّل القيم الثلاث الأولى ثم نفّذ:

```bash
APP=anapec-ematching-VOTRENOM        # يجب أن يكون فريدًا عالميًا
GH_USER=VOTRE_COMPTE_GITHUB
GH_REPO=anapec-ematching
RG=rg-anapec-ematching
LOC=francecentral

az group create -n $RG -l $LOC
az appservice plan create -g $RG -n plan-ematching --is-linux --sku F1
az webapp create -g $RG -p plan-ematching -n $APP --runtime "PYTHON:3.11"

az webapp config set -g $RG -n $APP --startup-file \
  "python -m uvicorn --factory ematching.api:app_factory --app-dir src --host 0.0.0.0 --port 8000"
```

إذا رُفضت المنطقة، جرّب منطقة أخرى مسموحة في اشتراكك. إذا كانت الخطة F1 غير متاحة، فالخطة B1 **مدفوعة** وتُخصم من رصيدك: راجع السعر أولًا.

### مفاتيح الـAPI والإعدادات

```bash
READER=$(openssl rand -hex 24); COUNSELOR=$(openssl rand -hex 24); ADMIN=$(openssl rand -hex 24)

az webapp config appsettings set -g $RG -n $APP -o none --settings \
  SCM_DO_BUILD_DURING_DEPLOYMENT=true \
  WEBSITES_PORT=8000 \
  EMATCHING_ENV=prod \
  EMATCHING_API_KEYS="$READER:reader,$COUNSELOR:counselor,$ADMIN:admin" \
  EMATCHING_DB=/tmp/ematching.db \
  EMATCHING_WEIGHTS_FILE=models/scoring_weights.json \
  EMATCHING_REFERENCE_SCORES=models/reference_scores.json \
  EMATCHING_SEED_DIR=data/dataset

echo "EMATCHING_SMOKE_KEY = $READER"
```

احفظ المفاتيح في مكان آمن، ولا تضعها في الكود ولا في لقطات الشاشة.

### السماح لـGitHub بالنشر (OIDC، بدون كلمة سر)

نستعمل *managed identity* لأن بعض الحسابات الجامعية تمنع إنشاء *App registration*.

```bash
az identity create -g $RG -n id-github-ematching
PRINCIPAL=$(az identity show -g $RG -n id-github-ematching --query principalId -o tsv)
SCOPE=$(az webapp show -g $RG -n $APP --query id -o tsv)

az role assignment create --assignee-object-id $PRINCIPAL \
  --assignee-principal-type ServicePrincipal --role "Website Contributor" --scope $SCOPE

az identity federated-credential create -g $RG --identity-name id-github-ematching \
  -n github-main --issuer https://token.actions.githubusercontent.com \
  --subject "repo:$GH_USER/$GH_REPO:ref:refs/heads/main" \
  --audiences api://AzureADTokenExchange

echo "AZURE_CLIENT_ID       = $(az identity show -g $RG -n id-github-ematching --query clientId -o tsv)"
echo "AZURE_TENANT_ID       = $(az account show --query tenantId -o tsv)"
echo "AZURE_SUBSCRIPTION_ID = $(az account show --query id -o tsv)"
echo "AZURE_WEBAPP_NAME     = $APP"
echo "AZURE_WEBAPP_URL      = https://$(az webapp show -g $RG -n $APP --query defaultHostName -o tsv)"
```

## 4. إعدادات GitHub

في الصفحة نفسها (`Secrets and variables > Actions`):

| النوع | الاسم |
|---|---|
| Secret | `AZURE_CLIENT_ID` |
| Secret | `AZURE_TENANT_ID` |
| Secret | `AZURE_SUBSCRIPTION_ID` |
| Secret | `EMATCHING_SMOKE_KEY` |
| **Variable** | `AZURE_WEBAPP_NAME` |
| **Variable** | `AZURE_WEBAPP_URL` (بدون `/` في النهاية) |

لا تفعّل *Deployment Center* في Azure: ينشئ workflow ثانيًا ينشر بدون اختبارات.

## 5. أول تشغيل

```bash
git init -b main
git add .
git commit -m "Pipeline MLOps e-matching"
git remote add origin https://github.com/VOTRE_COMPTE/anapec-ematching.git
git push -u origin main
```

افتح تبويب **Actions** وتابع المراحل الست. بعد النجاح افتح `/docs` و`/health` و`/metrics` على رابط Azure. القيمة `model_run_id` في `/health` يجب أن تساوي `mlflow_run_id` في الـartefact المسمى `trained-model`: هذا يثبت أن النموذج المنشور هو نفسه الذي تم التحقق منه.

## 6. Prometheus وGrafana

شغّل Docker Desktop. ضع اسم موقعك في `monitoring/prometheus.yml` (بدون `https://`) ثم:

```bash
make monitoring-up
make traffic URL=https://VOTRE-APPLICATION.azurewebsites.net KEY=VOTRE_CLE_READER
```

- Prometheus: <http://localhost:9090/targets> ويجب أن تكون الحالة **UP**.
- Grafana: <http://localhost:3000> (المستخدم `admin` وكلمة السر `admin`، ثم غيّرها). اللوحة والتنبيهات الثلاثة موجودة مسبقًا.

للتجربة على جهازك قبل Azure (مع `make run` على المنفذ 8000):

```bash
cd monitoring && PROM_CONFIG=prometheus.local.yml docker compose up -d
```

**مهم:** الخطة المجانية F1 محدودة بـ60 دقيقة CPU في اليوم. أوقف المراقبة بعد الانتهاء بـ`make monitoring-down`.

## 7. تجارب الجزء 11

لكل تجربة: عدّل، ثم commit، ثم push، ثم لقطة شاشة، ثم **أعد الكود كما كان** قبل التجربة التالية.

| # | التعديل | النتيجة المتوقعة |
|---|---|---|
| 1 | أضف `import os` في أعلى `src/ematching/explain.py` بعد سطر `from __future__` | فشل Ruff |
| 2 | في الملف نفسه، اكتب `", ".join( items )` بمسافات زائدة | فشل Black |
| 3 | في `tests/test_predict.py`، غيّر `== "/docs"` إلى `== "/faux"` | فشل Pytest |
| 4 | أضف دالة جديدة من نحو 25 سطرًا بلا أي اختبار في `src/ematching/` | فشل Quality Gate |
| 5 | في `ci-cd.yml`: `MIN_F1: "0.99"` | فشل `training` |
| 6 | في `ci-cd.yml`: `MAX_P95_MS: "1"` | فشل `performance` |
| 7 | أعد كل شيء كما كان | نشر ناجح على Azure |
| 8 | في `ci-cd.yml`، أضف `--min-gain 0.01` إلى أمر التدريب | نموذج جديد (المصدر `grille`) ونشر جديد |
| 9 | `az webapp stop -g rg-anapec-ematching -n $APP` ثم انتظر دقيقتين ثم `az webapp start ...` | تنبيه «Cible indisponible» |
| 10 | `make traffic URL=... KEY=...` | الرسوم في Grafana تتحرك |

في التجربة 4، الـQuality Gate يفحص **الكود الجديد فقط**، لذلك قد لا يفشل في أول تحليل للمشروع. جرّبها بعد أول نشر ناجح.

## 8. أخطاء شائعة

| الخطأ | السبب والحل |
|---|---|
| `Automatic Analysis is enabled` | أوقفه في SonarQube Cloud (الخطوة 2) |
| `AADSTS700213` أو `No matching federated identity` | الـsubject لا يطابق المستودع. رسالة الخطأ تعرض القيمة الصحيحة: انسخها في الـfederated credential |
| `AuthorizationFailed` عند Azure Login | انتظر بضع دقائق بعد إنشاء الدور ثم أعد تشغيل الـjob |
| فشل smoke test عند `/health` | راجع السجلات: `az webapp log tail -g $RG -n $APP` |
| خطأ 401 عند `/predict` | `EMATCHING_SMOKE_KEY` لا يساوي مفتاح reader في Azure |
| Quota exceeded | انتهت الدقائق المجانية لهذا اليوم |

## 9. بعد المناقشة

لحذف كل موارد Azure ووقف أي تكلفة (الحذف نهائي): `az group delete -n rg-anapec-ematching`
