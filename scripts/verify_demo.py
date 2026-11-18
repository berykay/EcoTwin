"""Verify the running local demo's telemetry, command acknowledgement and CO2 response.

Run after Docker Compose starts: py -3 scripts/verify_demo.py
Uses only Python standard library; temporarily changes the demo fan then restores it.

The simulator moves CO2 toward an equilibrium (about 4160 ppm with the fan off,
about 730 ppm with it on). The fan is therefore switched off first: that phase
always raises CO2, which guarantees the following fan-on phase starts above the
ventilated equilibrium and must fall, without hard-coding model numbers here.
"""
import argparse
import json
import time
from urllib.request import Request, urlopen


def verify(base, username='operator', password='123'):
    headers = {'Content-Type': 'application/json'}

    def request(path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = Request(base.rstrip('/') + path, data=data, headers=headers)
        with urlopen(req, timeout=5) as response:
            return response.status, json.load(response)

    # The fan command needs an Operator session (POST /api/session).
    _, session = request('/api/session', {'username': username, 'password': password})
    headers['Authorization'] = 'Bearer ' + session['token']

    def wait_for(predicate, label, timeout=20):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            _, room = request('/api/demo/room')
            if predicate(room):
                return room
            time.sleep(0.5)
        raise AssertionError('Timed out: ' + label)

    room = wait_for(lambda r: r['latest'] is not None and not r['stale'], 'fresh telemetry')
    latest = room['latest']
    original = latest['ventilation_on']
    run_id = latest['run_id']
    evidence = {'run_id': run_id, 'initial_sequence': latest['sequence']}

    def set_fan(enabled):
        status, command = request('/api/demo/ventilation', {'enabled': enabled})
        assert status == 202 and command['status'] == 'published'
        applied = wait_for(lambda r: r['latest'] is not None and not r['stale']
                           and r['latest']['run_id'] == run_id
                           and r['latest']['last_command_id'] == command['command_id']
                           and r['latest']['ventilation_on'] is enabled,
                           'device confirmation for ' + command['command_id'])
        return applied['latest']

    try:
        for enabled, label in [(False, 'fan_off'), (True, 'fan_on')]:
            first = set_fan(enabled)
            room = wait_for(lambda r: r['latest'] is not None and not r['stale']
                            and r['latest']['run_id'] == run_id
                            and r['latest']['sequence'] >= first['sequence'] + 2,
                            label + ' samples')
            last = room['latest']
            assert last['ventilation_on'] is enabled
            delta = last['co2_ppm'] - first['co2_ppm']
            if enabled:
                assert delta < 0, 'CO2 did not fall with the fan on'
            else:
                assert delta >= 0, 'CO2 fell with the fan off'
                # After many hours without ventilation CO2 can sit on its plateau.
                if first['co2_ppm'] < 4000:
                    assert delta > 0, 'CO2 did not rise with the fan off'
            history = room['history']
            assert history and all(x['run_id'] == run_id for x in history)
            sequences = [x['sequence'] for x in history]
            assert sequences == sorted(set(sequences)), 'History duplicates/order'
            assert history[-1]['sequence'] == last['sequence']
            assert all(x['received_at'] for x in history)
            evidence[label] = {'command_id': first['last_command_id'],
                               'co2_delta_ppm': delta, 'history_samples': len(history)}
    finally:
        set_fan(original)
    evidence['restored_ventilation_on'] = original
    print(json.dumps({'status': 'passed', 'evidence': evidence}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:5173')
    parser.add_argument('--username', default='operator', help='Operator account (default: demo account)')
    parser.add_argument('--password', default='123', help='its password (DEMO_PASSWORDS may have changed it)')
    args = parser.parse_args()
    verify(args.base_url, args.username, args.password)
