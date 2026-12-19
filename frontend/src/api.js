import axios from 'axios';
import {storage} from './storage';
const api=axios.create({baseURL:storage.getItem('te_resume_api_url')||import.meta.env.VITE_API_URL||'http://localhost:8000/api'});
api.interceptors.request.use(config=>{const token=storage.getItem('te_resume_token');if(token)config.headers.Authorization=`Bearer ${token}`;return config;});
export default api;
