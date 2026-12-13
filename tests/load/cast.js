import http from 'k6/http';
import { check } from 'k6';

const data = JSON.parse(open('../../test-results/load-tokens.json'));

export const options = {
  scenarios: {
    cast_ballots: {
      executor: 'shared-iterations',
      vus: 20,
      iterations: data.tokens.length,
      maxDuration: '5m',
    },
  },
  thresholds: {
    http_req_duration: ['p(95)<1000'],
    http_req_failed: ['rate<0.01'],
    checks: ['rate>0.99'],
  },
};

export default function () {
  const tokensPerVu = Math.ceil(data.tokens.length / 20);
  const tokenIndex = (__VU - 1) * tokensPerVu + __ITER;
  if (tokenIndex >= data.tokens.length) return;
  const ballotId = crypto.randomUUID();
  const response = http.post(
    `http://host.docker.internal:8001/api/v1/elections/${data.election_id}/ballots`,
    JSON.stringify({
      ballot_id: ballotId,
      option_id: data.option_id,
      token: data.tokens[tokenIndex],
    }),
    { headers: { 'Content-Type': 'application/json' } },
  );
  check(response, {
    'ballot accepted': (result) => result.status === 201,
    'signed receipt': (result) => !!result.json('signature'),
  });
}
