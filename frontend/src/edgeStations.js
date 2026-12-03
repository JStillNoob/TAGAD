import { apiRequest } from './api'

export function fetchEdgeStations() {
  return apiRequest('/api/auth/edge-stations/')
}

export function createEdgeStation(payload) {
  return apiRequest('/api/auth/edge-stations/', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateEdgeStation(id, payload) {
  return apiRequest(`/api/auth/edge-stations/${id}/`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export function rotateEdgeStationKey(id) {
  return apiRequest(`/api/auth/edge-stations/${id}/rotate-key/`, {
    method: 'POST',
  })
}

export function revokeEdgeStation(id) {
  return apiRequest(`/api/auth/edge-stations/${id}/revoke/`, {
    method: 'POST',
  })
}
