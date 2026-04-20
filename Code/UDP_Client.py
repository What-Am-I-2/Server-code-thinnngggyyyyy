import socket
Modified_Message = ""
Server_Address = ""
Server_Name="localhost"
Server_Port = 11001
Client_Socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

while True:
    User_Message=input("input a calculation please ")
    Client_Socket.sendto(User_Message.encode(), (Server_Name , Server_Port))
    Modified_Message,Server_Address = Client_Socket.recvfrom(2048)
    print (Modified_Message.decode())