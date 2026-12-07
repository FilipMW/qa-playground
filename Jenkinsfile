// Declarative pipeline: starts the apps under test, runs the test stages, then load tests with a
// performance gate. Reports are published either way.
//
// Test stages follow tests/<stage>/<api|ui>/: each leaf folder is a parallel branch and runs as
// its own pytest process with its own number of workers, so one folder's workers never pick up
// another folder's tests. The Library stage checks this repo's own code (lint, type check, the testing
// library's tests in tests/library) and needs no apps, so it runs before they start. tests/smoke
// checks that the running API matches the spec the tests were written for, so it runs right after
// the apps start. Performance gets an environment of its own (see the stage).

// Runs one test folder. Reports are named after it: reports/<report>-junit.xml, .html, -jira.json.
// pytest exit codes: 0 = all passed, 1 = some tests failed, 5 = no tests selected (e.g. a folder
// that has no tests yet), anything else = the run itself broke.
// Failed tests fail the build (red). A gate also stops it: the library tests and Smoke are gates,
// because when they fail nothing after them can be trusted. Other stages turn red and the build
// goes on, so one run still reports every stage. A broken run always stops the build.
// Named arguments: runPytest(folder: 'tests/smoke/api', report: 'smoke-api', extra: '-n 4', gate: true).
def runPytest(Map args) {
    String folder = args.folder
    String report = args.report
    String extra = args.extra ?: ''
    boolean gate = args.gate ?: false
    int status = sh(returnStatus: true, script: "uv run pytest ${folder} ${extra} " +
        "--junitxml=reports/${report}-junit.xml --html=reports/${report}.html --self-contained-html " +
        "--jira-results=reports/${report}-jira.json")
    if (status == 5) {
        echo "No tests selected in ${folder}"
    } else if (status == 1 && gate) {
        error("Failed tests in ${folder}: stopping the build, the later stages would not be meaningful")
    } else if (status == 1) {
        catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') { error("Failed tests in ${folder}") }
    } else if (status > 1) {
        error("pytest could not run ${folder} (exit code ${status})")
    }
}

// Ruff, the linter (configured in pyproject.toml), over all of the repo's Python. Each finding is a
// failed test case in reports/lint-junit.xml, so it shows in the test results; the console gets the
// readable version. Findings fail the build but don't stop it: unlike a broken check, a style issue
// doesn't make the later results wrong.
def runLint() {
    int status = sh(returnStatus: true, script: 'uv run ruff check --output-format=junit --output-file reports/lint-junit.xml')
    if (status == 1) {
        sh 'uv run ruff check || true'  // the findings with their source lines
        catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
            error('Lint findings: see above. `uv run ruff check --fix` applies the safe fixes.')
        }
    } else if (status > 1) {
        error("ruff could not run (exit code ${status})")
    }
}

// Pyright, the type checker (configured in pyproject.toml): the errors VS Code's Pylance shows,
// for src/qa and perf. Like lint findings, type errors fail the build but don't stop it.
// Exit codes: 0 = no errors, 1 = type errors, anything else = pyright itself failed. The pip
// package downloads Node on its first run; it's kept in the Jenkins home's cache.
def runTypeCheck() {
    int status = sh(returnStatus: true, script: 'uv run pyright')
    if (status == 1) {
        catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') { error('Type errors: see above.') }
    } else if (status > 1) {
        error("pyright could not run (exit code ${status})")
    }
}

// Browser options for the UI folders: base URL, and traces + screenshots kept for failed tests.
String uiArgs(String report) {
    return "--base-url \"\$BASE_URL\" --tracing retain-on-failure --screenshot only-on-failure --output test-results/${report}"
}

// The apps under test, on the build's own network, which this build (it runs inside the Jenkins
// container) joins to reach them by name: http://backend:8000 and so on. `services` limits the start
// to those services and what they depend on; empty starts everything.
def startApps(String services = '') {
    sh "docker compose \$COMPOSE_FILES up -d --build --wait ${services}"
    sh 'docker network connect "$QA_NETWORK" "$(hostname)"'
}

// Stops the apps and deletes their data (-v). Leaves the network first, otherwise Compose can't remove it.
// A failed stop is ignored by default (cleanup at the end of a build is best effort); with mustSucceed
// it stops the build, for a caller that needs the data gone before going on.
def stopApps(boolean mustSucceed = false) {
    sh 'docker network disconnect "$QA_NETWORK" "$(hostname)" || true'
    sh "docker compose \$COMPOSE_FILES down -v --remove-orphans${mustSucceed ? '' : ' || true'}"
}

// One Locust run: the locustfile plus the shape file for PERF_SCENARIO (perf/shapes/load.py or
// stress.py). PERF_USERS is the normal load (--base-users, 1x) and PERF_DURATION the run time (-t); an
// empty PERF_DURATION leaves -t out, so the shape's default applies.
def runLocust(String locustfile, String host, String report, String failRatio) {
    sh """
        uv run locust -f "perf/locustfiles/${locustfile}.py,perf/shapes/\${PERF_SCENARIO:-load}.py" --host "${host}" \\
            --headless --only-summary --base-users "\${PERF_USERS:-20}" \${PERF_DURATION:+--run-time "\$PERF_DURATION"} \\
            --p95-ms "\${P95_MS:-500}" --max-fail-ratio ${failRatio} \\
            --html reports/${report}.html --csv reports/${report}
    """
}

pipeline {
    agent any

    options {
        timestamps()
        timeout(time: 40, unit: 'MINUTES')  // a stress run takes ~4 min per journey
        buildDiscarder(logRotator(numToKeepStr: '20'))
        disableConcurrentBuilds()
    }

    parameters {
        choice(name: 'SUITE', choices: ['all', 'smoke'], description: 'smoke = Library and Smoke only: a quick check of a deployment, without Component, E2E and Performance')
        booleanParam(name: 'RUN_PERF', defaultValue: true, description: 'Run the Locust load tests')
        choice(name: 'PERF_SCENARIO', choices: ['load', 'stress'], description: 'load: ramp up, hold, ramp down. stress: 1x to 4x users, then recovery (see perf/shapes/)')
        string(name: 'PERF_USERS', defaultValue: '20', description: 'Normal load in simulated users (1x)')
        string(name: 'PERF_DURATION', defaultValue: '', description: 'Duration of each journey run, e.g. 90s, 5m. Empty = the scenario default (load 1m, stress 4m)')
        string(name: 'P95_MS', defaultValue: '500', description: 'Fail if the 95th percentile response time is above this (ms)')
    }

    environment {
        // One Docker network and Compose project per build, so builds never clash with each other
        // or with the stack you run on your machine. BUILD_TAG holds the job, branch or PR and
        // build number (build numbers repeat across branches); Docker wants lowercase names.
        QA_NETWORK           = "qa-ci-${env.BUILD_TAG.toLowerCase().replaceAll('[^a-z0-9]+', '-')}"
        COMPOSE_PROJECT_NAME = "qa-ci-${env.BUILD_TAG.toLowerCase().replaceAll('[^a-z0-9]+', '-')}"
        COMPOSE_FILES        = '-f docker-compose.yml -f docker-compose.ci.yml'

        // Service names on that network (Jenkins joins it in startApps()).
        // CONDUIT_URL is read by the qa library's settings (src/qa/utils/config.py).
        CONDUIT_URL = 'http://backend:8000/api'
        BASE_URL    = 'http://frontend'
        PERF_HOST   = 'http://perf-lab:8001'
        RW_HOST     = 'http://backend:8000'

        // Caches kept in the Jenkins home volume between builds.
        UV_CACHE_DIR             = '/var/jenkins_home/.cache/uv'
        PLAYWRIGHT_BROWSERS_PATH = '/var/jenkins_home/.cache/ms-playwright'
        UV_LINK_MODE             = 'copy'
    }

    stages {
        stage('Setup') {
            steps {
                sh 'bash scripts/setup-apps.sh'
                sh 'uv sync --frozen'
                // Models are generated from the committed schemas, not committed themselves.
                sh 'uv run python scripts/codegen.py'
                sh 'uv run playwright install chromium'
                sh 'mkdir -p reports test-results'
            }
        }

        stage('Library') {
            // This repo's own code, before any app starts: lint, type check, then the testing library's tests.
            steps {
                script {
                    runLint()
                    runTypeCheck()
                    runPytest(folder: 'tests/library', report: 'library', gate: true)
                }
            }
        }

        stage('Start apps') {
            steps { script { startApps() } }
        }

        stage('Smoke') {
            // One call per operation in the spec, plus a check that the running API serves the
            // committed spec. A gate: if the contract is off, the longer stages don't run.
            steps { script { runPytest(folder: 'tests/smoke/api', report: 'smoke-api', extra: '-n 4', gate: true) } }
        }

        stage('Component') {
            when { expression { params.SUITE != 'smoke' } }
            parallel {
                stage('API') { steps { script { runPytest(folder: 'tests/component/api', report: 'component-api', extra: '-n 4') } } }
                stage('UI')  { steps { script { runPytest(folder: 'tests/component/ui', report: 'component-ui', extra: "-n 2 ${uiArgs('component-ui')}") } } }
            }
        }

        stage('E2E') {
            when { expression { params.SUITE != 'smoke' } }
            parallel {
                stage('API') { steps { script { runPytest(folder: 'tests/e2e/api', report: 'e2e-api', extra: '-n 2') } } }
                stage('UI')  { steps { script { runPytest(folder: 'tests/e2e/ui', report: 'e2e-ui', extra: uiArgs('e2e-ui')) } } }
            }
        }

        stage('Performance') {
            // params are empty on a job's very first build (Jenkins learns them from this file),
            // so treat "not set" as "run"; runLocust gives the env vars defaults too.
            when { expression { params.RUN_PERF != false && params.SUITE != 'smoke' } }
            steps {
                // Unlike failed tests, a missed threshold fails the build (red): a performance gate.
                // With PERF_SCENARIO=stress the thresholds apply to the recovery stage (perf/common/thresholds.py).
                script {
                    // An environment of its own: a fresh database with only the load test's seed data, so
                    // the functional tests' leftovers can't change the timings. Only what the journeys call:
                    // no frontend. Builds of other branches can still run on the same host at the same time.
                    stopApps(true)
                    startApps('backend perf-lab')
                    runLocust('perflab', env.PERF_HOST, 'perf-perflab', '0.05')
                    runLocust('realworld', env.RW_HOST, 'perf-realworld', '0.01')
                }
            }
        }
    }

    post {
        always {
            junit testResults: 'reports/*-junit.xml', allowEmptyResults: true
            archiveArtifacts artifacts: 'reports/**, test-results/**', allowEmptyArchive: true
            publishHTML(target: [reportName: 'Test report', reportDir: 'reports',
                                 reportFiles: 'library.html,smoke-api.html,component-api.html,component-ui.html,e2e-api.html,e2e-ui.html',
                                 reportTitles: 'Library,Smoke: API,Component: API,Component: UI,E2E: API,E2E: UI',
                                 keepAll: true, alwaysLinkToLastBuild: true, allowMissing: true])
            publishHTML(target: [reportName: 'Load test report', reportDir: 'reports',
                                 reportFiles: 'perf-realworld.html,perf-perflab.html',
                                 reportTitles: 'RealWorld journey,perf-lab',
                                 keepAll: true, alwaysLinkToLastBuild: true, allowMissing: true])

            script { stopApps() }
        }
        cleanup {
            cleanWs()
        }
    }
}
