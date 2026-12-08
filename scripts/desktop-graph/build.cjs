// Run with the path to a Nowledge Mem source checkout with frontend dependencies.
const fs = require('node:fs')
const path = require('node:path')
const { createRequire } = require('node:module')
const root = path.resolve(process.argv[2])
const frontend = path.join(root, 'nowledge-graph')
const deps = path.join(frontend, 'node_modules')
const fromFrontend = createRequire(path.join(frontend, 'package.json'))
const esbuild = createRequire(fromFrontend.resolve('vite/package.json'))('esbuild')
const adapter = path.join(frontend, 'mcp-app/src')
const local = name => path.join(__dirname, name)
const output = local('../../static/desktop-graph/minigraph.js')
const localeRoot = path.join(frontend, 'src/i18n/locales')
const resources = Object.fromEntries(fs.readdirSync(localeRoot, {withFileTypes: true})
  .filter(dir => dir.isDirectory()).map(({name}) => {
    const messages = ns => JSON.parse(fs.readFileSync(path.join(localeRoot, name, ns + '.json')))
    return [name, { feed: { graph: messages('feed').graph }, common: { close: messages('common').close } }]
  }))
const explorer = fs.readFileSync(path.join(root,
  'nmem-rs/crates/nmem-server/src/assets/mcp-app/graph-explorer.html'), 'utf8')
const css = explorer.match(/<style[^>]*>([\s\S]+?)<\/style>/)[1]
esbuild.build({
  entryPoints: [local('widget.tsx')], bundle: true, format: 'iife', platform: 'browser',
  jsx: 'automatic', minify: true, legalComments: 'eof', nodePaths: [deps],
  define: { 'process.env.NODE_ENV': '"production"' }, outfile: output,
  banner: {js: '/* Nowledge Mem MiniGraph */\n{const s=document.createElement("style");s.textContent='
    + JSON.stringify(css) + ';document.head.append(s)}'},
  alias: {
    '@/hooks/useTheme': path.join(adapter, 'theme-stub.tsx'), '@/i18n': local('translations.ts'),
    '@': path.join(frontend, 'src'), '@graph-adapter': adapter,
  },
  plugins: [{name: 'snapshot', setup(build) {
    build.onResolve({filter: /^\.\/stores\/feed-store$/}, () => ({path: path.join(adapter, 'feed-store-stub.ts')}))
    build.onResolve({filter: /^@antv\/layout$/}, () => ({path: path.join(adapter, 'layout-shim.ts')}))
    build.onResolve({filter: /^graph-translations$/}, () => ({path:'graph-translations', namespace:'messages'}))
    build.onLoad({filter: /.*/, namespace:'messages'}, () => ({contents: JSON.stringify(resources), loader: 'json'}))
  }}],
}).catch(() => {process.exitCode = 1})
