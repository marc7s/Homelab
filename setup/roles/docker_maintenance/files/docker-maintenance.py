#!/usr/bin/env python3
"""Nightly maintenance of the public containers on the docker VM, run by the docker-maintenance systemd timer.

1. Applies the patch updates: pulls the images of each project again and recreates only the containers whose image changed.
   The compose files use minor version tags, so a newer image for the same tag is a patch. Built images are left alone.
2. Scans the images of the running containers with Trivy, and reports the vulnerabilities that have a fixed version.
   Those are the ones the patch updates could not fix: they need a newer minor or major version, or a rebuild.

Nothing is sent when everything is fine, so a Discord message always means something needs to be looked at.
Installed by the docker_maintenance role in `setup/docker-setup.yml`, configured in /etc/docker-maintenance/config.json.
Run it with `--dry-run` to see what it would do, without recreating containers, removing images or sending to Discord.
"""
import argparse
import json
import subprocess
import urllib.request

CONFIG_PATH = '/etc/docker-maintenance/config.json'
DISCORD_LIMIT = 1900  # Discord allows 2000 characters per message
MAX_CVES_PER_IMAGE = 5


def run(args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def project_containers(project):
    """The running containers of a compose project, with their image and compose working directory."""
    output = run(['docker', 'ps', '--filter', f'label=com.docker.compose.project={project}',
                  '--format', '{{json .}}'])
    containers = [json.loads(line) for line in output.splitlines() if line]
    return [{
        'image': container['Image'],
        'working_dir': run(['docker', 'inspect', container['ID'], '--format',
                            '{{index .Config.Labels "com.docker.compose.project.working_dir"}}']).strip(),
        'config_files': run(['docker', 'inspect', container['ID'], '--format',
                             '{{index .Config.Labels "com.docker.compose.project.config_files"}}']).strip(),
    } for container in containers]


def patch(project, containers, dry_run):
    """Pulls newer images for the same tags and recreates the containers whose image changed."""
    # The same compose file and project directory the deploy-docker role used, so the containers are not recreated for anything else
    compose = ['docker', 'compose', '--project-name', project, '--project-directory', containers[0]['working_dir']]
    for config_file in containers[0]['config_files'].split(','):
        compose += ['--file', config_file]
    if dry_run:
        print(run(compose + ['--dry-run', 'up', '--detach', '--no-build', '--pull', 'always']), end='')
        return
    run(compose + ['pull', '--quiet', '--ignore-buildable'])
    run(compose + ['up', '--detach', '--no-build', '--quiet-pull'])


def scan(image, config):
    """The fixable vulnerabilities in an image, and whether its operating system is no longer supported."""
    output = run(['docker', 'run', '--rm',
                  '--volume', '/var/run/docker.sock:/var/run/docker.sock:ro',
                  '--volume', 'docker-maintenance-trivy-cache:/root/.cache/',
                  config['trivy_image'], 'image', '--quiet', '--scanners', 'vuln',
                  '--severity', config['severities'], '--ignore-unfixed', '--format', 'json', image])
    report = json.loads(output)
    vulnerabilities = {}
    for result in report.get('Results', []):
        for vulnerability in result.get('Vulnerabilities') or []:
            vulnerabilities.setdefault(vulnerability['VulnerabilityID'], vulnerability)
    end_of_life = report.get('Metadata', {}).get('OS', {}).get('EOSL', False)
    return list(vulnerabilities.values()), end_of_life


def describe(image, vulnerabilities, end_of_life):
    lines = []
    if vulnerabilities:
        counts = ', '.join(f'{sum(v["Severity"] == severity for v in vulnerabilities)} {severity.lower()}'
                           for severity in ('CRITICAL', 'HIGH') if any(v['Severity'] == severity for v in vulnerabilities))
        lines.append(f'**{image}**: {counts}')
        ordered = sorted(vulnerabilities, key=lambda v: (v['Severity'] != 'CRITICAL', v['VulnerabilityID']))
        for vulnerability in ordered[:MAX_CVES_PER_IMAGE]:
            lines.append(f'- {vulnerability["VulnerabilityID"]} ({vulnerability["Severity"].lower()}): '
                         f'{vulnerability["PkgName"]} {vulnerability["InstalledVersion"]} -> {vulnerability["FixedVersion"]}')
        if len(ordered) > MAX_CVES_PER_IMAGE:
            lines.append(f'- and {len(ordered) - MAX_CVES_PER_IMAGE} more')
    if end_of_life:
        lines.append(f'**{image}**: the operating system of the image no longer gets security updates')
    return lines


def notify(webhook, lines):
    print('\n'.join(lines))
    if not webhook:
        return
    message = '\n'.join(lines)
    if len(message) > DISCORD_LIMIT:
        message = message[:DISCORD_LIMIT] + '\n... (see `journalctl -u docker-maintenance`)'
    request = urllib.request.Request(webhook, data=json.dumps({'content': message}).encode(),
                                     headers={'Content-Type': 'application/json', 'User-Agent': 'docker-maintenance'})
    urllib.request.urlopen(request, timeout=30)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dry-run', action='store_true', help='only show what would be done')
    dry_run = parser.parse_args().dry_run
    with open(CONFIG_PATH, encoding='utf-8') as config_file:
        config = json.load(config_file)

    problems = []  # Reported, so a broken maintenance run is never silent
    findings = []
    images = set()
    for project in config['projects']:
        try:
            containers = project_containers(project)
            if not containers:
                problems.append(f'- {project}: no running containers')
                continue
            patch(project, containers, dry_run)
            images.update(container['image'] for container in project_containers(project))
        except subprocess.CalledProcessError as error:
            problems.append(f'- {project}: patch update failed: {(error.stderr or "").strip()[-300:]}')

    for image in sorted(images):
        try:
            vulnerabilities, end_of_life = scan(image, config)
            findings += describe(image, vulnerabilities, end_of_life)
        except (subprocess.CalledProcessError, json.JSONDecodeError) as error:
            problems.append(f'- {image}: scan failed: {(getattr(error, "stderr", "") or str(error)).strip()[-300:]}')

    if not dry_run:
        run(['docker', 'image', 'prune', '--force'])  # The images replaced by the patch updates

    lines = []
    if findings:
        lines += [':warning: **Vulnerabilities in the public containers** that the nightly patch updates did not fix. '
                  'Update to a newer minor or major version (or rebuild the self-built images) after testing it in DEV:'] + findings
    if problems:
        lines += [':x: **The docker maintenance had problems:**'] + problems
    if lines:
        notify('' if dry_run else config['discord_webhook'], lines)
    else:
        print(f'Patched and scanned {len(images)} images, no fixable vulnerabilities found')


if __name__ == '__main__':
    main()
