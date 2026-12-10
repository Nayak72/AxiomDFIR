"""Deterministic generator for expanded AxiomDFIR V2.1 synthetic datasets and complete manifests.
Preserves datasets_original/ untouched. Uses fictional identities and RFC 5737 documentation IP ranges.
"""
from pathlib import Path
import csv
import json

ROOT = Path(__file__).resolve().parents[1] / 'datasets'


def write_file(folder: Path, filename: str, rows: list[dict]):
    if filename.endswith('.json'):
        (folder / filename).write_text(json.dumps(rows, indent=2) + '\n')
    else:
        fieldnames = []
        for row in rows:
            for k in row.keys():
                if k not in fieldnames:
                    fieldnames.append(k)
        with (folder / filename).open('w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)


def build_network(scenario: str) -> list[dict]:
    rows = [
        {
            'event_id': 'N0',
            'timestamp': '2026-11-29T09:12:00Z',
            'hostname': 'PC01',
            'source_ip': '192.0.2.10',
            'destination_ip': '198.51.100.20',
            'bytes': 120000000,
            'direction': 'outbound',
            'expected_transfer': 'false',
            'expected_destination': 'false' if scenario in ('account_compromise', 'insider_misuse') else 'true',
        },
        {
            'event_id': 'N1',
            'timestamp': '2026-11-29T09:12:30Z',
            'hostname': 'PC01',
            'source_ip': '192.0.2.10',
            'destination_ip': '198.51.100.20',
            'bytes': 48000,
            'direction': 'outbound',
            'expected_transfer': 'false',
            'expected_destination': 'false' if scenario in ('account_compromise', 'insider_misuse') else 'true',
        },
        {
            'event_id': 'N2',
            'timestamp': '2026-11-29T09:13:15Z',
            'hostname': 'PC01',
            'source_ip': '198.51.100.20',
            'destination_ip': '192.0.2.10',
            'bytes': 4200,
            'direction': 'inbound',
            'expected_transfer': 'true',
            'expected_destination': 'true',
        },
        # Background flows on unrelated hosts / destinations (filtered out by scope)
        {
            'event_id': 'N3',
            'timestamp': '2026-11-29T09:04:00Z',
            'hostname': 'PC01',
            'source_ip': '192.0.2.10',
            'destination_ip': '203.0.113.15',
            'bytes': 18500,
            'direction': 'outbound',
            'expected_transfer': 'true',
            'expected_destination': 'true',
        },
        {
            'event_id': 'N4',
            'timestamp': '2026-11-29T09:06:00Z',
            'hostname': 'PC02',
            'source_ip': '192.0.2.25',
            'destination_ip': '203.0.113.40',
            'bytes': 64000,
            'direction': 'outbound',
            'expected_transfer': 'true',
            'expected_destination': 'true',
        },
        {
            'event_id': 'N5',
            'timestamp': '2026-11-29T09:15:00Z',
            'hostname': 'PC02',
            'source_ip': '192.0.2.25',
            'destination_ip': '203.0.113.99',
            'bytes': 2500000,
            'direction': 'outbound',
            'expected_transfer': 'true',
            'expected_destination': 'true',
        },
        {
            'event_id': 'N6',
            'timestamp': '2026-11-29T09:20:00Z',
            'hostname': 'SRV-APP01',
            'source_ip': '192.0.2.50',
            'destination_ip': '203.0.113.12',
            'bytes': 92000,
            'direction': 'inbound',
            'expected_transfer': 'true',
            'expected_destination': 'true',
        },
        {
            'event_id': 'N7',
            'timestamp': '2026-11-29T11:40:00Z',
            'hostname': 'PC01',
            'source_ip': '192.0.2.10',
            'destination_ip': '203.0.113.15',
            'bytes': 12400,
            'direction': 'outbound',
            'expected_transfer': 'true',
            'expected_destination': 'true',
        },
    ]
    if scenario == 'incomplete_evidence':
        for i in range(8, 20):
            rows.append({
                'event_id': f'N{i}',
                'timestamp': f'2026-11-29T09:{20 + i:02}:00Z',
                'hostname': 'PC02' if i % 2 == 0 else 'SRV-APP01',
                'source_ip': '192.0.2.25' if i % 2 == 0 else '192.0.2.50',
                'destination_ip': '203.0.113.50',
                'bytes': 5000 + i * 320,
                'direction': 'outbound' if i % 3 else 'inbound',
                'expected_transfer': 'true',
                'expected_destination': 'true',
            })
    return rows


def build_authentication(scenario: str) -> list[dict]:
    unusual = scenario in ('account_compromise', 'contradictory_evidence')
    brute_force = scenario == 'account_compromise'
    rows = [
        {
            'event_id': 'A0',
            'timestamp': '2026-11-29T09:00:00Z',
            'username': 'employee01',
            'hostname': 'PC01',
            'source_ip': '192.0.2.77' if unusual else '192.0.2.10',
            'status': 'failed' if brute_force else 'success',
            'source_known': 'false' if unusual else 'true',
            'session_id': 'S-101',
        },
        {
            'event_id': 'A1',
            'timestamp': '2026-11-29T09:01:00Z',
            'username': 'employee01',
            'hostname': 'PC01',
            'source_ip': '192.0.2.77' if unusual else '192.0.2.10',
            'status': 'failed' if brute_force else 'logout' if unusual else 'success',
            'source_known': 'false' if unusual else 'true',
            'session_id': 'S-101',
        },
        {
            'event_id': 'A2',
            'timestamp': '2026-11-29T09:03:00Z',
            'username': 'employee01',
            'hostname': 'PC01',
            'source_ip': '192.0.2.77' if unusual else '192.0.2.10',
            'status': 'success' if brute_force else 'logout' if unusual else 'success',
            'source_known': 'false' if unusual else 'true',
            'session_id': 'S-101',
        },
        {
            'event_id': 'A3',
            'timestamp': '2026-11-29T09:25:00Z',
            'username': 'employee01',
            'hostname': 'PC01',
            'source_ip': '192.0.2.77' if unusual else '192.0.2.10',
            'status': 'logout',
            'source_known': 'false' if unusual else 'true',
            'session_id': 'S-101',
        },
        # Background activity on other accounts, hosts, or out-of-window times
        {
            'event_id': 'A4',
            'timestamp': '2026-11-29T09:05:00Z',
            'username': 'intern03',
            'hostname': 'PC02',
            'source_ip': '192.0.2.25',
            'status': 'success',
            'source_known': 'true',
            'session_id': 'S-204',
        },
        {
            'event_id': 'A5',
            'timestamp': '2026-11-29T09:07:00Z',
            'username': 'admin02',
            'hostname': 'SRV-APP01',
            'source_ip': '192.0.2.55',
            'status': 'success',
            'source_known': 'true',
            'session_id': 'S-301',
        },
        {
            'event_id': 'A6',
            'timestamp': '2026-11-29T09:11:00Z',
            'username': 'intern03',
            'hostname': 'PC01',
            'source_ip': '192.0.2.25',
            'status': 'success',
            'source_known': 'true',
            'session_id': 'S-205',
        },
        {
            'event_id': 'A7',
            'timestamp': '2026-11-29T07:15:00Z',
            'username': 'employee01',
            'hostname': 'PC01',
            'source_ip': '192.0.2.10',
            'status': 'success',
            'source_known': 'true',
            'session_id': 'S-090',
        },
    ]
    return rows


def build_file_activity(scenario: str) -> tuple[str, list[dict]]:
    if scenario in ('account_compromise', 'insider_misuse'):
        rows = [
            {
                'event_id': 'F0',
                'timestamp': '2026-11-29T09:06:00Z',
                'username': 'employee01',
                'hostname': 'PC01',
                'file_name': 'records.csv',
                'operation': 'open',
                'sensitive': 'true',
                'access_type': 'interactive',
                'expected_activity': 'false',
                'session_id': 'S-101',
            },
            {
                'event_id': 'F1',
                'timestamp': '2026-11-29T09:08:00Z',
                'username': 'employee01',
                'hostname': 'PC01',
                'file_name': 'records.csv',
                'operation': 'read',
                'sensitive': 'true',
                'access_type': 'interactive',
                'expected_activity': 'false',
                'session_id': 'S-101',
            },
            {
                'event_id': 'F2',
                'timestamp': '2026-11-29T09:09:30Z',
                'username': 'employee01',
                'hostname': 'PC01',
                'file_name': 'records.csv',
                'operation': 'copy',
                'sensitive': 'true',
                'access_type': 'interactive',
                'expected_activity': 'false',
                'session_id': 'S-101',
            },
            {
                'event_id': 'F3',
                'timestamp': '2026-11-29T09:11:00Z',
                'username': 'employee01',
                'hostname': 'PC01',
                'file_name': 'archive_export.zip',
                'operation': 'write',
                'sensitive': 'true',
                'access_type': 'interactive',
                'expected_activity': 'false',
                'session_id': 'S-101',
            },
            # Background records on unrelated hosts/accounts
            {
                'event_id': 'F4',
                'timestamp': '2026-11-29T09:07:00Z',
                'username': 'intern03',
                'hostname': 'PC02',
                'file_name': 'handbook.pdf',
                'operation': 'read',
                'sensitive': 'false',
                'access_type': 'interactive',
                'expected_activity': 'true',
                'session_id': 'S-204',
            },
            {
                'event_id': 'F5',
                'timestamp': '2026-11-29T09:10:00Z',
                'username': 'intern03',
                'hostname': 'PC01',
                'file_name': 'meeting_notes.txt',
                'operation': 'read',
                'sensitive': 'false',
                'access_type': 'interactive',
                'expected_activity': 'true',
                'session_id': 'S-205',
            },
            {
                'event_id': 'F6',
                'timestamp': '2026-11-29T09:14:00Z',
                'username': 'admin02',
                'hostname': 'SRV-APP01',
                'file_name': 'app.log',
                'operation': 'read',
                'sensitive': 'false',
                'access_type': 'service',
                'expected_activity': 'true',
                'session_id': 'S-301',
            },
            {
                'event_id': 'F7',
                'timestamp': '2026-11-29T07:20:00Z',
                'username': 'employee01',
                'hostname': 'PC01',
                'file_name': 'daily_plan.txt',
                'operation': 'read',
                'sensitive': 'false',
                'access_type': 'interactive',
                'expected_activity': 'true',
                'session_id': 'S-090',
            },
        ]
        return 'file_activity.csv', rows

    # Backup scenarios: backup01 executes JOB01 on PC01 to 198.51.100.20 (contextually relevant)
    # plus unrelated background JOB99 on PC02 and routine employee01/intern03 file reads
    rows = [
        {
            'event_id': 'F0',
            'timestamp': '2026-11-29T09:05:00Z',
            'username': 'employee01',
            'hostname': 'PC01',
            'file_name': 'daily_summary.txt',
            'operation': 'read',
            'sensitive': 'false',
            'access_type': 'interactive',
            'expected_activity': 'true',
            'session_id': 'S-101',
        },
        {
            'event_id': 'F1',
            'timestamp': '2026-11-29T09:08:00Z',
            'username': 'backup01',
            'hostname': 'PC01',
            'file_name': 'records.csv',
            'operation': 'backup_started',
            'access_type': 'service',
            'job_id': 'JOB01',
            'authorization_reference': 'AUTH-123',
            'destination_ip': '198.51.100.20',
            'bytes_transferred': 120000000,
        },
        {
            'event_id': 'F2',
            'timestamp': '2026-11-29T09:10:00Z',
            'username': 'backup01',
            'hostname': 'PC01',
            'file_name': 'records.csv',
            'operation': 'read',
            'access_type': 'service',
            'job_id': 'JOB01',
            'authorization_reference': 'AUTH-123',
            'destination_ip': '198.51.100.20',
        },
        {
            'event_id': 'F3',
            'timestamp': '2026-11-29T09:11:30Z',
            'username': 'backup01',
            'hostname': 'PC01',
            'file_name': 'records.csv',
            'operation': 'backup_completed',
            'access_type': 'service',
            'job_id': 'JOB01',
            'authorization_reference': 'AUTH-123',
            'job_status': 'success',
            'destination_ip': '198.51.100.20',
            'bytes_transferred': 120000000,
        },
        # Unrelated background backup job on PC02 to different destination
        {
            'event_id': 'F4',
            'timestamp': '2026-11-29T09:14:00Z',
            'username': 'backup01',
            'hostname': 'PC02',
            'file_name': 'hr_archive.tar',
            'operation': 'backup_started',
            'access_type': 'service',
            'job_id': 'JOB99',
            'authorization_reference': 'AUTH-999',
            'destination_ip': '203.0.113.99',
            'bytes_transferred': 2500000,
        },
        {
            'event_id': 'F5',
            'timestamp': '2026-11-29T09:15:10Z',
            'username': 'backup01',
            'hostname': 'PC02',
            'file_name': 'hr_archive.tar',
            'operation': 'backup_completed',
            'access_type': 'service',
            'job_id': 'JOB99',
            'authorization_reference': 'AUTH-999',
            'job_status': 'success',
            'destination_ip': '203.0.113.99',
            'bytes_transferred': 2500000,
        },
        {
            'event_id': 'F6',
            'timestamp': '2026-11-29T09:16:00Z',
            'username': 'intern03',
            'hostname': 'PC02',
            'file_name': 'handbook.pdf',
            'operation': 'read',
            'sensitive': 'false',
            'access_type': 'interactive',
            'expected_activity': 'true',
            'session_id': 'S-204',
        },
        {
            'event_id': 'F7',
            'timestamp': '2026-11-29T07:20:00Z',
            'username': 'employee01',
            'hostname': 'PC01',
            'file_name': 'daily_summary.txt',
            'operation': 'open',
            'sensitive': 'false',
            'access_type': 'interactive',
            'expected_activity': 'true',
            'session_id': 'S-090',
        },
    ]
    return 'file_activity.json', rows


SCENARIOS = {
    'account_compromise': {
        'display_name': 'Account Compromise',
        'description': 'Synthetic workstation compromise scenario with unfamiliar logins, sensitive file reads, and unexpected outbound transfer.',
        'default_severity': 'high',
        'default_investigator': 'A. Rivera (Lab)',
        'default_scope': {
            'target_hostname': 'PC01',
            'account': 'employee01',
            'destination_ip': '198.51.100.20',
            'start_time': '2026-11-29T08:55:00Z',
            'end_time': '2026-11-29T09:35:00Z',
        },
        'available_sources': {'network': True, 'authentication': True, 'file_activity': True},
        'source_authorization': {'network': True, 'authentication': True, 'file_activity': True},
        'baseline_notes': 'Includes RFC 5737 background traffic on PC02/SRV-APP01 and out-of-window logins for scope isolation.',
    },
    'insider_misuse': {
        'display_name': 'Insider Misuse',
        'description': 'Synthetic insider-risk scenario showing known-source logins combined with unexpected sensitive interactive file reads.',
        'default_severity': 'medium',
        'default_investigator': 'M. Chen (Lab)',
        'default_scope': {
            'target_hostname': 'PC01',
            'account': 'employee01',
            'destination_ip': '198.51.100.20',
            'start_time': '2026-11-29T08:55:00Z',
            'end_time': '2026-11-29T09:35:00Z',
        },
        'available_sources': {'network': True, 'authentication': True, 'file_activity': True},
        'source_authorization': {'network': True, 'authentication': True, 'file_activity': True},
        'baseline_notes': 'Tests differentiation between unfamiliar external login and known-credential sensitive access.',
    },
    'authorized_backup': {
        'display_name': 'Authorized Backup',
        'description': 'Synthetic legitimate backup scenario where contextual service backup records explain an unexpected outbound alert.',
        'default_severity': 'low',
        'default_investigator': 'S. Patel (Lab)',
        'default_scope': {
            'target_hostname': 'PC01',
            'account': 'employee01',
            'destination_ip': '198.51.100.20',
            'start_time': '2026-11-29T08:55:00Z',
            'end_time': '2026-11-29T09:35:00Z',
        },
        'available_sources': {'network': True, 'authentication': True, 'file_activity': True},
        'source_authorization': {'network': True, 'authentication': True, 'file_activity': True},
        'baseline_notes': 'Demonstrates contextual correlation of backup01 JOB01 and qualified contradiction review.',
    },
    'incomplete_evidence': {
        'display_name': 'Incomplete Evidence',
        'description': 'Synthetic scenario with only network telemetry available; authentication and file-activity logs are unavailable.',
        'default_severity': 'medium',
        'default_investigator': 'K. Nayak (Lab)',
        'default_scope': {
            'target_hostname': 'PC01',
            'destination_ip': '198.51.100.20',
            'start_time': '2026-11-29T08:55:00Z',
            'end_time': '2026-11-29T09:35:00Z',
        },
        'available_sources': {'network': True, 'authentication': False, 'file_activity': False},
        'source_authorization': {'network': True, 'authentication': True, 'file_activity': True},
        'baseline_notes': 'Demonstrates tied model support and appropriate abstention when corroborating sources are unavailable.',
    },
    'contradictory_evidence': {
        'display_name': 'Contradictory Evidence',
        'description': 'Synthetic mixed-signal scenario combining unfamiliar authentication with a corroborated backup job.',
        'default_severity': 'high',
        'default_investigator': 'D. Alvarez (Lab)',
        'default_scope': {
            'target_hostname': 'PC01',
            'account': 'employee01',
            'destination_ip': '198.51.100.20',
            'start_time': '2026-11-29T08:55:00Z',
            'end_time': '2026-11-29T09:35:00Z',
        },
        'available_sources': {'network': True, 'authentication': True, 'file_activity': True},
        'source_authorization': {'network': True, 'authentication': True, 'file_activity': True},
        'baseline_notes': 'Demonstrates Adaptive V2 preventing premature stopping before file-activity corroboration.',
    },
}


def main():
    for sid, cfg in SCENARIOS.items():
        d = ROOT / sid
        d.mkdir(parents=True, exist_ok=True)
        # Clean old file_activity extensions if switching csv/json
        write_file(d, 'network.csv', build_network(sid))
        if cfg['available_sources']['authentication']:
            write_file(d, 'authentication.csv', build_authentication(sid))
        if cfg['available_sources']['file_activity']:
            fname, frows = build_file_activity(sid)
            write_file(d, fname, frows)
        manifest = {
            'scenario_id': sid,
            'display_name': cfg['display_name'],
            'description': cfg['description'],
            'synthetic': True,
            'initial_source': 'network',
            'default_scope': cfg['default_scope'],
            'default_investigator': cfg['default_investigator'],
            'default_severity': cfg['default_severity'],
            'available_sources': cfg['available_sources'],
            'source_authorization': cfg['source_authorization'],
            'estimated_collection_costs': {'network': 4, 'authentication': 3, 'file_activity': 5},
            'baseline_notes': cfg['baseline_notes'],
        }
        (d / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
