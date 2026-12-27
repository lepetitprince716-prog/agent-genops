// Rules that find faults in the scripts of the page and of the editor. None of them is about style.
const typed = require('typescript-eslint')
const path = require('node:path')

module.exports = [
  { ignores: ['**/node_modules/**', '**/captured/**', '**/*.min.js'] },
  {
    files: ['underlight/**/*.js', 'underlight/**/*.mjs', 'addons/**/*.js'],
    plugins: { typed: typed.plugin, own: { rules: { gone: require('./gone.js'), heard: require('./heard.js') } } },
    languageOptions: { ecmaVersion: 'latest', sourceType: 'module' },
    linterOptions: { reportUnusedDisableDirectives: 'error' },
    rules: {
      'constructor-super': 'error', 'for-direction': 'error', 'getter-return': 'error', 'no-async-promise-executor': 'error', 'no-class-assign': 'error', 'no-compare-neg-zero': 'error',
      'no-const-assign': 'error', 'no-constant-binary-expression': 'error', 'no-dupe-args': 'error', 'no-dupe-class-members': 'error', 'no-dupe-else-if': 'error', 'no-dupe-keys': 'error',
      'no-duplicate-case': 'error', 'no-ex-assign': 'error', 'no-fallthrough': 'error', 'no-func-assign': 'error', 'no-import-assign': 'error', 'no-invalid-regexp': 'error',
      'no-loss-of-precision': 'error', 'no-self-assign': ['error', { props: false }], 'no-self-compare': 'error', 'no-setter-return': 'error', 'no-sparse-arrays': 'error', 'no-this-before-super': 'error',
      'no-unexpected-multiline': 'error', 'no-unreachable': 'error', 'no-unreachable-loop': 'error', 'no-unsafe-finally': 'error', 'no-unsafe-negation': 'error', 'no-unsafe-optional-chaining': 'error',
      'no-unused-private-class-members': 'error', 'no-use-before-define': ['error', { functions: false, classes: false, variables: false }], 'no-useless-backreference': 'error', 'use-isnan': 'error', 'valid-typeof': 'error',
      'no-unused-vars': ['error', { args: 'none', caughtErrors: 'none', ignoreRestSiblings: true }], 'eqeqeq': ['error', 'always', { null: 'ignore' }], 'array-callback-return': 'error',
      'no-shadow-restricted-names': 'error', 'no-redeclare': 'error', 'no-empty-character-class': 'error', 'no-control-regex': 'off', 'no-implied-eval': 'error',
      'own/gone': 'error', 'own/heard': 'error',
      'no-restricted-syntax': ['error', { selector: 'MemberExpression[property.name="isComposing"]', message: 'Safari has ended the word by then: ask composes() of dom.js' }],
    },
  },
  // The tour puts the functions of this file into a page by their names.
  { files: ['underlight/cards/tour/hand.js'], rules: { 'no-unused-vars': 'off' } },
  {
    files: ['underlight/desk/page/**/*.js', 'underlight/editor/**/*.js', 'underlight/fonts/*.js'],
    languageOptions: { parser: typed.parser, parserOptions: { project: path.join(__dirname, 'tsconfig.json'), tsconfigRootDir: __dirname } },
    rules: { 'typed/no-floating-promises': 'error', 'typed/no-misused-promises': ['error', { checksVoidReturn: false }], 'typed/no-for-in-array': 'error', 'typed/no-base-to-string': 'error' },
  },
]
