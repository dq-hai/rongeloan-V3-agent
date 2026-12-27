import {createApp} from 'vue'
import App from './Shell.vue'
import {report} from './api'
import './theme.css'
const app=createApp(App)
app.config.errorHandler=report
app.mount('#app')
