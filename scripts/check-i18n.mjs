import fs from 'node:fs'

const langs = ['uz', 'ru', 'en']

function flatten(value, prefix = '') {
  const keys = {}
  for (const [key, item] of Object.entries(value)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (item && typeof item === 'object' && !Array.isArray(item)) {
      Object.assign(keys, flatten(item, path))
    } else {
      keys[path] = item
    }
  }
  return keys
}

async function checkWeb() {
  const maps = {}
  for (const lang of langs) {
    const module = await import(new URL(`../frontend/src/i18n/${lang}.js`, import.meta.url))
    maps[lang] = flatten(module.default)
  }
  const base = new Set(Object.keys(maps.uz))
  let problems = 0
  for (const lang of langs.slice(1)) {
    const keys = new Set(Object.keys(maps[lang]))
    const missing = [...base].filter((key) => !keys.has(key))
    const extra = [...keys].filter((key) => !base.has(key))
    if (missing.length || extra.length) {
      problems += missing.length + extra.length
      console.log(`${lang}: missing ${missing.length}, extra ${extra.length}`)
      if (missing.length) console.log('  missing:', missing.slice(0, 12).join(', '))
      if (extra.length) console.log('  extra:', extra.slice(0, 12).join(', '))
    }
    const empty = [...keys].filter((key) => maps[lang][key] === '' || maps[lang][key] == null)
    if (empty.length) {
      problems += empty.length
      console.log(`${lang}: empty values`, empty.slice(0, 12).join(', '))
    }
  }
  console.log(`Web: ${base.size} source keys, ${problems} problems`)
  return problems
}

function checkMobile() {
  const source = fs.readFileSync(new URL('../mobile/lib/i18n.dart', import.meta.url), 'utf8')
  const sections = {}
  for (const lang of langs) {
    const match = source.match(new RegExp(`'${lang}': \\{([\\s\\S]*?)\\n    \\},`))
    if (!match) {
      console.log(`mobile ${lang}: section not found`)
      continue
    }
    sections[lang] = new Set([...match[1].matchAll(/^\s*'([^']+)':/gm)].map((row) => row[1]))
  }
  const base = sections.uz
  if (!base) return 1
  let problems = 0
  for (const lang of langs.slice(1)) {
    const keys = sections[lang]
    if (!keys) {
      problems += 1
      continue
    }
    const missing = [...base].filter((key) => !keys.has(key))
    const extra = [...keys].filter((key) => !base.has(key))
    problems += missing.length + extra.length
    if (missing.length) console.log(`mobile ${lang}: missing`, missing.slice(0, 12).join(', '))
    if (extra.length) console.log(`mobile ${lang}: extra`, extra.slice(0, 12).join(', '))
  }
  console.log(`Mobile: ${base.size} source keys, ${problems} problems`)
  return problems
}

const problems = (await checkWeb()) + checkMobile()
process.exit(problems ? 1 : 0)
