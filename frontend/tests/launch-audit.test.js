import test from 'node:test'
import assert from 'node:assert/strict'
import { access, readdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const frontendRoot = path.resolve(__dirname, '..')
const srcRoot = path.join(frontendRoot, 'src')
const publicRoot = path.join(frontendRoot, 'public')

async function walkVueFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true })
  const files = []
  for (const entry of entries) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      files.push(...await walkVueFiles(full))
    } else if (entry.name.endsWith('.vue')) {
      files.push(full)
    }
  }
  return files
}

test('every internal RouterLink and static router navigation points to a registered route', async () => {
  const routerSource = await readFile(path.join(srcRoot, 'router', 'index.js'), 'utf8')
  const registeredPaths = new Set()
  for (const match of routerSource.matchAll(/path:\s*'([^']+)'/g)) {
    const routePath = match[1]
    if (!routePath.includes(':')) {
      registeredPaths.add(routePath)
    }
  }

  const vueFiles = await walkVueFiles(srcRoot)
  const brokenLinks = []
  for (const file of vueFiles) {
    const source = await readFile(file, 'utf8')
    const patterns = [
      /\bto="(\/[^"#?]*)"/g,
      /\bpath:\s*'(\/[^'#?]*)'/g,
      /router\.(?:push|replace)\(\s*'(\/[^'#?]*)'\s*\)/g,
    ]
    for (const pattern of patterns) {
      for (const match of source.matchAll(pattern)) {
        const target = match[1]
        if (!registeredPaths.has(target)) {
          brokenLinks.push(`${path.relative(frontendRoot, file)} -> ${target}`)
        }
      }
    }
  }

  assert.deepEqual(brokenLinks, [], `Broken internal links detected:\n${brokenLinks.join('\n')}`)
})

test('every illustration and public asset referenced in Vue views exists on disk and uses compressed WebP', async () => {
  const vueFiles = await walkVueFiles(srcRoot)
  const missing = []
  const uncompressed = []
  for (const file of vueFiles) {
    const source = await readFile(file, 'utf8')
    for (const match of source.matchAll(/src="(\/illustrations\/[^"]+)"/g)) {
      const assetPath = match[1]
      if (assetPath.endsWith('.png')) {
        uncompressed.push(`${path.relative(frontendRoot, file)} -> ${assetPath}`)
      }
      const diskPath = path.join(publicRoot, assetPath.replace(/^\//, ''))
      try {
        await access(diskPath)
      } catch {
        missing.push(`${path.relative(frontendRoot, file)} -> ${assetPath}`)
      }
    }
  }

  assert.deepEqual(missing, [], `Missing public assets:\n${missing.join('\n')}`)
  assert.deepEqual(uncompressed, [], `Uncompressed PNG illustrations still referenced:\n${uncompressed.join('\n')}`)
})
