import { defineConfig, mergeConfig } from 'vitest/config'

import viteConfig from './vite.config.ts'

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['./src/test/setup.ts'],
      css: false,
      restoreMocks: true,
      // `npm run test:coverage` (Phase 8). The shadcn/ui components are generated code;
      // the thresholds stop a change that leaves new code untested.
      coverage: {
        provider: 'v8',
        include: ['src/**/*.{ts,tsx}'],
        exclude: [
          'src/**/*.test.{ts,tsx}',
          'src/test/**',
          'src/api/schema.d.ts',
          'src/components/ui/**',
          'src/main.tsx',
        ],
        reporter: ['text-summary', 'text', 'html'],
        thresholds: { statements: 85, branches: 75, functions: 80, lines: 85 },
      },
    },
  }),
)
