# Certificados intermedios

Algunos servidores oficiales no envían su certificado intermedio, y Python no puede verificar la conexión aunque el
certificado sea válido. Aquí se guarda ese intermedio público para completar la cadena; la verificación sigue
completa contra las raíces del sistema (nada se desactiva).

- `sectigo_rsa_ov.pem`: «Sectigo RSA Organization Validation Secure Server CA» (emitido por USERTrust RSA),
  de http://crt.sectigo.com/SectigoRSAOrganizationValidationSecureServerCA.crt. Lo necesita mapas.igac.gov.co
  (IGAC, Colombia). Vence el 31-dic-2030.
