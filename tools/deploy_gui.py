#!/usr/bin/env python3
"""A small web GUI for running the deployment playbooks.

It does not contain any deployment logic of its own: it reads the playbooks in `Configuration/deploy`,
lets you pick the environments, pipelines and tags, and runs the matching `ansible-playbook` commands.
Pipelines are the playbooks, and the tags are the tags in them.

Run it from WSL with `python3 tools/deploy_gui.py` and open the printed URL in your browser.
"""

import argparse
import html
import json
import os
import re
import secrets
import shlex
import subprocess
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit('PyYAML is required: sudo apt install python3-yaml')

REPO_ROOT = Path(__file__).resolve().parent.parent
DEPLOY_DIRECTORY = REPO_ROOT / 'Configuration' / 'deploy'
# The environments the playbooks accept, as validated by the deploy-docker role
ENVIRONMENT_SPEC = REPO_ROOT / 'deploy' / 'roles' / 'deploy-docker' / 'meta' / 'argument_specs.yml'
MODES = ('all', 'only', 'except')

# Conditions on the environment in `when`, for example `env | default('') == 'prod'` or `env in ['dev', 'prod']`
ENV_VARIABLE = r"\benv\b(?:\s*\|\s*default\([^)]*\))?"
ENV_COMPARISON = re.compile(ENV_VARIABLE + r"\s*(==|!=)\s*['\"]([^'\"]+)['\"]")
ENV_MEMBERSHIP = re.compile(ENV_VARIABLE + r"\s+(not\s+)?in\s+\[([^\]]*)\]")


def as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def read_environments():
    spec = yaml.safe_load(ENVIRONMENT_SPEC.read_text())
    try:
        return list(spec['argument_specs']['main']['options']['env']['choices'])
    except (KeyError, TypeError):
        raise ValueError(f'No `env` choices found in {ENVIRONMENT_SPEC.relative_to(REPO_ROOT)}')


def task_environments(task, environments):
    """The environments a task runs in, from the conditions on `env` in its `when` (all of them have to be true)"""
    allowed = set(environments)
    for condition in as_list(task.get('when')):
        condition = str(condition)
        for operator, value in ENV_COMPARISON.findall(condition):
            allowed = allowed & {value} if operator == '==' else allowed - {value}
        for negated, values in ENV_MEMBERSHIP.findall(condition):
            listed = {v.strip().strip('\'"') for v in values.split(',') if v.strip()}
            allowed = allowed - listed if negated else allowed & listed
    return allowed


def read_tasks(tasks, environments, inherited_tags=(), inherited_envs=None):
    """The tasks Ansible runs, with the tags and environments they get from themselves and the blocks they are in.
    Tags on a block apply to every task in it, and so do the conditions in `when`"""
    for task in tasks or []:
        # A list rather than a set, to keep the order they are written in
        tags = list(dict.fromkeys([*inherited_tags, *as_list(task.get('tags'))]))
        for key in ('include_role', 'ansible.builtin.include_role', 'include_tasks', 'ansible.builtin.include_tasks'):
            if isinstance(task.get(key), dict):
                tags = list(dict.fromkeys([*tags, *as_list((task[key].get('apply') or {}).get('tags'))]))
        envs = task_environments(task, environments) & (inherited_envs if inherited_envs is not None else set(environments))
        if 'block' in task:
            for key in ('block', 'rescue', 'always'):
                yield from read_tasks(task.get(key), environments, tags, envs)
        else:
            yield {'name': str(task.get('name', '(unnamed task)')), 'tags': tags, 'environments': envs}


def read_pipeline(path, environments):
    """The tasks of a playbook, and its tags with the tasks each of them runs, in the order they appear"""
    plays = yaml.safe_load(path.read_text()) or []
    tasks = [task for play in plays for task in read_tasks(play.get('tasks'), environments, as_list(play.get('tags')))]
    tags = {}
    for task in tasks:
        for tag in task['tags']:
            info = tags.setdefault(tag, {'tag': tag, 'tasks': [], 'environments': set()})
            info['tasks'].append(task['name'])
            info['environments'] |= task['environments']
    return tasks, list(tags.values())


def read_configuration():
    """Everything the GUI offers, read from the files every time, so changes to the playbooks show up right away"""
    environments = read_environments()
    pipelines = {}
    for path in sorted(DEPLOY_DIRECTORY.glob('*.yml')):
        name = path.stem.removesuffix('-deploy')
        tasks, tags = read_pipeline(path, environments)
        pipelines[name] = {'name': name, 'path': str(path.relative_to(REPO_ROOT)), 'tasks': tasks, 'tags': tags}
    return environments, pipelines


def to_json(environments, pipelines):
    def ordered(envs):
        return [env for env in environments if env in envs]
    return {'environments': environments, 'pipelines': [
        {'name': pipeline['name'], 'path': pipeline['path'],
         'tags': [{**tag, 'environments': ordered(tag['environments'])} for tag in pipeline['tags']]}
        for pipeline in pipelines.values()]}


def build_commands(request):
    """The ansible-playbook commands for a selection. Only environments, playbooks and tags read from the files are accepted.
    A command is left out if none of the tasks it would run, run in that environment"""
    environments, pipelines = read_configuration()
    selected_envs = [env for env in environments if env in request.get('environments', [])]
    if not selected_envs:
        raise ValueError('Select at least one environment')
    selections = [s for s in request.get('pipelines', []) if s.get('name') in pipelines]
    if not selections:
        raise ValueError('Select at least one pipeline')
    selections.sort(key=lambda s: list(pipelines).index(s['name']))

    commands, skipped = [], []
    for env in selected_envs:
        for selection in selections:
            pipeline = pipelines[selection['name']]
            mode, tags = selection.get('mode'), set(selection.get('tags', []))
            if mode not in MODES:
                raise ValueError(f'Unknown mode for {pipeline["name"]}')
            unknown = tags - {tag['tag'] for tag in pipeline['tags']}
            if unknown:
                raise ValueError(f'Unknown tags for {pipeline["name"]}: {", ".join(sorted(unknown))}')

            command = ['ansible-playbook', pipeline['path'], '--extra-vars', f'env={env}']
            if mode == 'only':
                if not tags:
                    raise ValueError(f'Select the tags to deploy in {pipeline["name"]}')
                runs = [task for task in pipeline['tasks'] if tags & set(task['tags'])]
                command += ['--tags', ','.join(sorted(tags))]
            else:
                runs = [task for task in pipeline['tasks'] if not tags & set(task['tags'])]
                if mode == 'except' and tags:
                    command += ['--skip-tags', ','.join(sorted(tags))]
            if any(env in task['environments'] for task in runs):
                commands.append(command)
            else:
                skipped.append(f'{pipeline["name"]} in {env}: nothing selected runs in {env}')
    if not commands:
        raise ValueError('Nothing to deploy: ' + '; '.join(skipped))
    return commands, skipped


class Job:
    """The deployment that is running, one at a time"""

    def __init__(self):
        self.lock = threading.Lock()
        self.lines = []
        self.commands = []
        self.running = False
        self.exit_code = None
        self.cancelled = False
        self.process = None

    def start(self, commands):
        with self.lock:
            if self.running:
                raise ValueError('A deployment is already running')
            self.lines, self.commands = [], commands
            self.running, self.exit_code, self.cancelled = True, None, False
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        exit_code = 0
        for command in self.commands:
            if self.cancelled:
                break
            self.lines.append(f'$ {shlex.join(command)}')
            self.process = subprocess.Popen(
                command, cwd=REPO_ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                text=True, bufsize=1, env={**os.environ, 'ANSIBLE_NOCOLOR': '1', 'PYTHONUNBUFFERED': '1'},
            )
            for line in self.process.stdout:
                self.lines.append(line.rstrip('\n'))
            exit_code = self.process.wait()
            if exit_code != 0:
                self.lines.append(f'Stopped: the command exited with code {exit_code}')
                break
        if self.cancelled:
            self.lines.append('Cancelled')
            exit_code = exit_code or 1
        self.exit_code, self.running, self.process = exit_code, False, None

    def cancel(self):
        self.cancelled = True
        if self.process:
            self.process.terminate()

    def status(self, since):
        return {'running': self.running, 'exit_code': self.exit_code, 'commands': [shlex.join(c) for c in self.commands],
                'lines': self.lines[since:], 'next': len(self.lines)}


class Handler(BaseHTTPRequestHandler):
    token = ''
    job = None
    allowed_hosts = set()

    def log_message(self, *args):
        pass

    def _send(self, status, body, content_type='application/json'):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def _host_allowed(self):
        # Rejects requests for other host names, which protects against DNS rebinding
        return self.headers.get('Host', '') in self.allowed_hosts

    def do_GET(self):
        if not self._host_allowed():
            return self._send(HTTPStatus.FORBIDDEN, {'error': 'Unknown host'})
        path, _, query = self.path.partition('?')
        if path == '/':
            return self._send(HTTPStatus.OK, PAGE.replace('__TOKEN__', html.escape(self.token)), 'text/html; charset=utf-8')
        if self.headers.get('X-Deploy-Token') != self.token:
            return self._send(HTTPStatus.FORBIDDEN, {'error': 'Missing token'})
        if path == '/api/configuration':
            try:
                return self._send(HTTPStatus.OK, to_json(*read_configuration()))
            except (OSError, yaml.YAMLError, ValueError) as error:
                return self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {'error': str(error)})
        if path == '/api/job':
            since = int(dict(p.split('=', 1) for p in query.split('&') if '=' in p).get('since', 0))
            return self._send(HTTPStatus.OK, self.job.status(since))
        return self._send(HTTPStatus.NOT_FOUND, {'error': 'Not found'})

    def do_POST(self):
        # The custom header also makes browsers refuse cross-site requests without a preflight, which is never allowed
        if not self._host_allowed() or self.headers.get('X-Deploy-Token') != self.token:
            return self._send(HTTPStatus.FORBIDDEN, {'error': 'Forbidden'})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            if self.path == '/api/preview':
                commands, skipped = build_commands(body)
                return self._send(HTTPStatus.OK, {'commands': [shlex.join(c) for c in commands], 'skipped': skipped})
            if self.path == '/api/deploy':
                self.job.start(build_commands(body)[0])
                return self._send(HTTPStatus.OK, {'started': True})
            if self.path == '/api/cancel':
                self.job.cancel()
                return self._send(HTTPStatus.OK, {'cancelled': True})
        except (ValueError, OSError, yaml.YAMLError) as error:
            return self._send(HTTPStatus.BAD_REQUEST, {'error': str(error)})
        return self._send(HTTPStatus.NOT_FOUND, {'error': 'Not found'})


def unlock_vault():
    """Runs the vault password script once in the terminal, so `pass` can ask for the GPG passphrase and cache it"""
    print('Unlocking the vault password, enter your GPG passphrase if asked...')
    result = subprocess.run(['sh', 'vault_pass.sh'], cwd=REPO_ROOT, stdout=subprocess.DEVNULL)
    if result.returncode != 0:
        print('Could not get the vault password, deployments will fail until `pass show ansible-vault-password` works')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--skip-unlock', action='store_true', help='Do not unlock the vault password at startup')
    args = parser.parse_args()

    if not DEPLOY_DIRECTORY.is_dir():
        sys.exit(f'{DEPLOY_DIRECTORY} does not exist')
    if not args.skip_unlock:
        unlock_vault()

    Handler.token = secrets.token_urlsafe(32)
    Handler.job = Job()
    Handler.allowed_hosts = {f'localhost:{args.port}', f'127.0.0.1:{args.port}'}
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Deploy GUI running on http://localhost:{args.port} (Ctrl+C to stop)')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        Handler.job.cancel()


PAGE = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Homelab Deploy</title>
<style>
  :root { --bg: #f6f7f9; --card: #fff; --text: #1d2127; --muted: #626a75; --border: #d9dde3; --accent: #2f6fde; --ok: #1d8a4e; --bad: #c33a3a; --log: #11151a; --logtext: #d6dde6; }
  @media (prefers-color-scheme: dark) { :root { --bg: #14171b; --card: #1d2127; --text: #e4e8ee; --muted: #9aa3ae; --border: #333a43; --accent: #5b93f0; --ok: #43b47a; --bad: #e06464; --log: #0b0e11; } }
  * { box-sizing: border-box; }
  body { margin: 0; font: 15px/1.45 system-ui, sans-serif; background: var(--bg); color: var(--text); }
  main { max-width: 1100px; margin: 0 auto; padding: 24px 16px 48px; }
  h1 { font-size: 22px; margin: 0 0 4px; }
  .muted { color: var(--muted); }
  section { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 16px; margin-top: 16px; }
  h2 { font-size: 16px; margin: 0 0 12px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px 20px; align-items: center; }
  .pipelines { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; }
  .pipeline { border: 1px solid var(--border); border-radius: 8px; padding: 12px; }
  .pipeline.off .tags, .pipeline.off select { opacity: .45; pointer-events: none; }
  .pipeline header { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }
  .pipeline header label { font-weight: 600; }
  select { font: inherit; padding: 4px 6px; border-radius: 6px; border: 1px solid var(--border); background: var(--card); color: var(--text); }
  .tags label { display: grid; grid-template-columns: auto 1fr; column-gap: 6px; padding: 3px 0; }
  .tags code { font-weight: 600; }
  .tags .tasks { grid-column: 2; font-size: 12.5px; color: var(--muted); }
  .tags.all input { visibility: hidden; }
  .disabled { color: var(--muted); }
  .badge { font-size: 11px; border: 1px solid var(--border); border-radius: 10px; padding: 0 6px; margin-left: 6px; color: var(--muted); text-transform: uppercase; }
  pre { margin: 0; white-space: pre-wrap; word-break: break-all; }
  .commands { background: var(--bg); border: 1px solid var(--border); border-radius: 6px; padding: 10px; font-size: 13px; min-height: 40px; }
  .log { background: var(--log); color: var(--logtext); border-radius: 6px; padding: 10px; font-size: 12.5px; height: 460px; overflow: auto; }
  button { font: inherit; padding: 8px 18px; border-radius: 6px; border: 1px solid var(--border); background: var(--card); color: var(--text); cursor: pointer; }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
  button:disabled { opacity: .5; cursor: default; }
  #status.ok { color: var(--ok); } #status.bad { color: var(--bad); }
</style>
</head>
<body>
<main>
  <h1>Homelab Deploy</h1>
  <div class="muted">Runs the <code>ansible-playbook</code> commands shown below. Pipelines are the playbooks in <code>Configuration/deploy</code>, with the tags in them. Each tag lists the tasks it runs.</div>

  <section>
    <h2>Environment</h2>
    <div class="row" id="envs">Loading...</div>
    <div class="muted" style="font-size: 13px; margin-top: 6px">Several environments run one after another, in this order.</div>
  </section>

  <section>
    <h2>Pipelines</h2>
    <div class="pipelines" id="pipelines">Loading...</div>
  </section>

  <section>
    <h2>Commands</h2>
    <pre class="commands" id="commands"></pre>
    <div class="muted" id="skipped" style="font-size: 13px; margin-top: 6px"></div>
    <div class="row" style="margin-top: 12px">
      <button class="primary" id="deploy">Deploy</button>
      <button id="cancel" disabled>Cancel</button>
      <span id="status" class="muted"></span>
    </div>
  </section>

  <section>
    <h2>Output</h2>
    <pre class="log" id="log"></pre>
  </section>
</main>
<script>
const TOKEN = '__TOKEN__';
const $ = (id) => document.getElementById(id);
let next = 0, polling = null;

async function api(method, path, body) {
  const response = await fetch(path, { method, headers: { 'X-Deploy-Token': TOKEN, 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}

function element(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attributes)) {
    if (key === 'class') node.className = value; else if (key in node) node[key] = value; else node.setAttribute(key, value);
  }
  node.append(...children);
  return node;
}

let ENVIRONMENTS = [];

function tagCheckbox(tag) {
  const label = element('label', { title: tag.tasks.join('\n') },
    element('input', { type: 'checkbox', value: tag.tag }),
    element('span', {}, element('code', { textContent: tag.tag })));
  // Only shown for tags that do not run in every environment
  if (tag.environments.length !== ENVIRONMENTS.length) label.lastChild.append(element('span', { class: 'badge', textContent: tag.environments.length ? tag.environments.join(', ') + ' only' : 'never runs' }));
  const tasks = [...new Set(tag.tasks)];
  label.append(element('span', { class: 'tasks', textContent: tasks.length > 4 ? `${tasks.slice(0, 4).join(', ')} and ${tasks.length - 4} more` : tasks.join(', ') }));
  return label;
}

function renderEnvironments(environments) {
  ENVIRONMENTS = environments;
  $('envs').replaceChildren(...environments.map((env, index) =>
    element('label', {}, element('input', { type: 'checkbox', name: 'env', value: env, checked: index === environments.length - 1 }), ' ', env.toUpperCase())));
}

function renderPipelines(pipelines) {
  const container = $('pipelines');
  container.replaceChildren();
  for (const pipeline of pipelines) {
    const tags = element('div', { class: 'tags all' }, ...pipeline.tags.map(tagCheckbox));
    const mode = element('select', {},
      element('option', { value: 'all', textContent: 'All tags' }),
      element('option', { value: 'only', textContent: 'Only these tags' }),
      element('option', { value: 'except', textContent: 'All except these tags' }));
    const enabled = element('input', { type: 'checkbox' });
    const card = element('div', { class: 'pipeline off', 'data-name': pipeline.name },
      element('header', {}, element('label', {}, enabled, ' ', element('code', { textContent: pipeline.path.split('/').pop() })), mode),
      tags);
    enabled.addEventListener('change', () => { card.classList.toggle('off', !enabled.checked); preview(); });
    mode.addEventListener('change', () => { tags.classList.toggle('all', mode.value === 'all'); preview(); });
    tags.addEventListener('change', preview);
    container.append(card);
  }
}

function selection() {
  const environments = [...document.querySelectorAll('input[name=env]:checked')].map((input) => input.value);
  const pipelines = [...document.querySelectorAll('.pipeline:not(.off)')].map((card) => {
    const mode = card.querySelector('select').value;
    const tags = mode === 'all' ? [] : [...card.querySelectorAll('.tags input:checked')].map((input) => input.value);
    return { name: card.dataset.name, mode, tags };
  });
  return { environments, pipelines };
}

async function preview() {
  try {
    const { commands, skipped } = await api('POST', '/api/preview', selection());
    $('commands').textContent = commands.join('\n');
    $('skipped').textContent = skipped.length ? 'Left out: ' + skipped.join('; ') : '';
    $('deploy').disabled = polling !== null;
  } catch (error) {
    $('commands').textContent = error.message;
    $('skipped').textContent = '';
    $('deploy').disabled = true;
  }
}

async function poll() {
  const job = await api('GET', `/api/job?since=${next}`);
  const log = $('log');
  const atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
  if (job.lines.length) log.textContent += job.lines.join('\n') + '\n';
  if (atBottom) log.scrollTop = log.scrollHeight;
  next = job.next;
  if (!job.running) {
    clearInterval(polling); polling = null;
    $('cancel').disabled = true;
    $('status').textContent = job.exit_code === 0 ? 'Finished' : 'Failed';
    $('status').className = job.exit_code === 0 ? 'ok' : 'bad';
    preview();
  }
}

$('deploy').addEventListener('click', async () => {
  const target = selection();
  if (!confirm(`Run these commands?\n\n${$('commands').textContent}`)) return;
  try {
    await api('POST', '/api/deploy', target);
    $('log').textContent = ''; next = 0;
    $('deploy').disabled = true; $('cancel').disabled = false;
    $('status').textContent = 'Running...'; $('status').className = 'muted';
    polling = setInterval(poll, 1000);
  } catch (error) { alert(error.message); }
});

$('cancel').addEventListener('click', () => api('POST', '/api/cancel'));
$('envs').addEventListener('change', preview);

api('GET', '/api/configuration').then(({ environments, pipelines }) => { renderEnvironments(environments); renderPipelines(pipelines); preview(); })
  .catch((error) => { $('pipelines').textContent = error.message; });
</script>
</body>
</html>
'''

if __name__ == '__main__':
    main()
