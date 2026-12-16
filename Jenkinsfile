// CI on the estate Jenkins. The shared `snowmonkey` library (operations repository
// npomfret/snowmonkey-proxy-common, jenkins-pilot/library/) owns how legs run:
// one exact revision, an empty workspace per leg, branch polling and a nightly
// scheduled by jenkins-pilot/repositories.json.
//
// A green build proves the library and CLI compile, every TypeScript test source
// type-checks, and the unit suite passes against that day's npm registry and the
// Node on the shared build Mac. The suite replaces fetch and reads no capture, so
// it never reaches App Store Connect: nothing here proves compatibility with the
// live API.
@Library('snowmonkey') _

// The agent reads no shell profile, so the toolchain is asserted first: it fails
// in seconds and names what is missing.
def toolchain = [name: 'toolchain', command: '''
command -v node >/dev/null 2>&1 || { echo "this agent has no node on PATH" >&2; exit 1; }
node -e 'const v = process.versions.node; if (+v.split(".")[0] < 22) { console.error("package.json engines wants Node >=22; this agent has " + v); process.exit(1); }'
node --version
npm --version
''']
// The lockfile is the pinned input: ci fails on a disagreement with package.json
// rather than quietly rewriting it.
def install = [name: 'install', command: 'npm ci']
// npm's debug log stays with the leg's archived evidence instead of outliving
// the build in ~/.npm/_logs.
def npmLogs = ['npm_config_logs_dir={logs}/npm']

snowmonkeyPipeline(legs: [
    [name: 'Compile', timeoutMinutes: 10, environment: npmLogs,
     steps: [toolchain, install,
             [name: 'compile', command: 'npm run build && npx --no-install tsc -p tsconfig.test.json']]],
    [name: 'Static Checks', timeoutMinutes: 10, environment: npmLogs,
     steps: [toolchain, install, [name: 'checks', command: 'npm run verify:checks']]],
    [name: 'Unit Tests', timeoutMinutes: 10, environment: npmLogs, junit: 'out-tsc/junit.xml',
     artifacts: ['out-tsc/junit.xml'],
     steps: [toolchain, install, [name: 'tests', command: 'npm run verify:tests']]],
])
