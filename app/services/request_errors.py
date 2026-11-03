class RequestServiceError(RuntimeError):
    def __init__(self, status_code: int, codigo: str, mensaje: str):
        self.status_code = status_code
        self.codigo = codigo
        self.mensaje = mensaje
