import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.dirname(fileURLToPath(import.meta.url));
const srcRoot = path.join(root, 'src');

/** Pack app/main.js and @brookesia/service into app/app.js for the runtime / .bpk. */
export default {
  mode: process.env.NODE_ENV === 'development' ? 'development' : 'production',
  context: srcRoot,
  entry: './app/main.js',
  output: {
    path: path.join(srcRoot, 'app'),
    filename: 'app.js',
  },
  optimization: {
    splitChunks: false,
    runtimeChunk: false,
  },
  devtool: false,
};
