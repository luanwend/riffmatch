import http from 'k6/http'
import ws from 'k6/ws'
import { check, sleep } from 'k6'

const baseUrl = __ENV.BASE_URL || 'http://localhost:8080'
const wsUrl = baseUrl.replace(/^http/, 'ws')

export const options = {
  scenarios: {
    http_users: {
      executor: 'constant-vus',
      exec: 'httpUsers',
      vus: 100,
      duration: '5m',
    },
    socket_users: {
      executor: 'constant-vus',
      exec: 'socketUsers',
      vus: 500,
      duration: '5m',
      startTime: '10s',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500'],
    checks: ['rate>0.99'],
  },
}

export function httpUsers() {
  const response = http.get(`${baseUrl}/health/ready`)
  check(response, { 'ready returns 200': (result) => result.status === 200 })
  sleep(1)
}

export function socketUsers() {
  const cookie = __ENV.SESSION_COOKIE
  if (!cookie) {
    throw new Error('SESSION_COOKIE is required for the authenticated Socket.IO scenario')
  }
  const response = ws.connect(
    `${wsUrl}/socket.io/?EIO=4&transport=websocket`,
    { headers: { Cookie: `riffmatch_session=${cookie}` } },
    (socket) => {
      socket.on('message', (message) => {
        if (String(message).startsWith('0')) socket.send('40')
      })
      socket.setTimeout(() => socket.close(), 295000)
    },
  )
  check(response, { 'socket upgraded': (result) => result && result.status === 101 })
}
