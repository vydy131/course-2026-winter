import http from 'k6/http';
import { check } from 'k6';

const data = JSON.parse(open('../../test-results/load-tokens.json'));

export const options = {
  vus: 20,
  duration: '1m',
  thresholds: {
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
  },
};

export default function () {
  const response = http.get(`http://host.docker.internal:8001/api/v1/public/elections/${data.published_election_id}/results`);
  check(response, {
    'results status 200': (result) => result.status === 200,
    'three ballots': (result) => result.json('results.ballot_count') === 3,
  });
}
