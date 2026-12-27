// Lets the preparation scripts import 'three' from vendor/ without npm: node --import ./register-three.mjs <script>
import { register } from 'node:module';
register('./three-resolver.mjs', import.meta.url);
