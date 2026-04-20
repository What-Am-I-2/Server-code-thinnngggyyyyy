import socket
Server_Host= "127.0.0.1"
Server_Port = 11000
Received_Message = ""
Server_Address = ""

Client_Socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

Client_Socket.connect((Server_Host, Server_Port))

File_Opener = input ("please enter a text file")

Word_Storage = []
with open (File_Opener, "r") as file:
    for line in file:
        line = line.split()
        for i in line: 
            Word_Storage.append(i)


bytes = 0
Words = ""
Word_counter = 0
for i in Word_Storage:
    print(Words)
    bytes += len(i.encode("utf-8"))
    
    if bytes >= 512:
       Client_Socket.sendall(Words.encode())
       Received_Message, Server_Address = Client_Socket.recvfrom(4096)
       print(Received_Message.decode())
       bytes = 0  
       Words = i
    else:
        Words += i

for i in Word_Storage:
     