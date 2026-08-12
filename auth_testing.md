# Auth Testing

## Credentials
- Coordenador: coordenador@apriscozn.com / Aprisco@2026
- Líder: ana.lider@apriscozn.com / Lider@2026

## API
curl -X POST http://localhost:8001/api/auth/login -H "Content-Type: application/json" -d '{"email":"coordenador@apriscozn.com","password":"Aprisco@2026"}'
# returns { user, access_token }
curl http://localhost:8001/api/auth/me -H "Authorization: Bearer <token>"

Frontend uses Bearer token from localStorage via Authorization header.
