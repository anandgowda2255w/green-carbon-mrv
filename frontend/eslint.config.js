import js from '@eslint/js'
import ts from 'typescript-eslint'
import globals from 'globals'
export default ts.config({ignores:['src/schema.d.ts']},js.configs.recommended,...ts.configs.recommended,
 {files:['**/*.{ts,tsx}'],languageOptions:{globals:{...globals.browser,...globals.node}}})
