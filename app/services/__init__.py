import os
import ssl

# Function to create an SSL context

def get_ssl_cert_path():
    service_cert_dir = os.path.join(os.path.dirname(__file__), "../certs")
    ssl_cert = os.path.join(service_cert_dir, "qa-backend-hostname/cacerts.crt")

    return ssl_cert


def get_ssl_context():
    service_cert_dir = os.path.join(os.path.dirname(__file__), "../certs")
    ssl_cert = os.path.join(service_cert_dir, "qa-backend-hostname/cacerts.crt")
    
    # Validate the certificate path and create SSL context
    if ssl_cert:
        return ssl.create_default_context(cafile=ssl_cert)
    else:
        # Return False if no certificate is provided
        return False

# Make get_ssl_context callable from other modules in this folder
__all__ = ["get_ssl_context"]