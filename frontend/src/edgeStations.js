import { apiRequest } from './api.js'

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

export function edgeStationLaunchCommand(stationKey, backendUrl = '') {
  const safeKey = String(stationKey || '').trim()
  const base = String(backendUrl || '').trim().replace(/\/+$/, '') || 'https://your-tagad-host'
  return `$env:TAGAD_STATION_KEY="${safeKey}"; .\\scripts\\tagad.ps1 start -EdgeOnly -BackendUrl ${base}`
}
