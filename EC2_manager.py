from datetime import datetime
from fileinput import filename
import json

import boto3
import botocore


class EC2Manager:
    
    def __init__(self, region_name='eu-central-1', bucket_name="ec2manager-bucket"):
        self.region = region_name
        self.instance_ids = []
        self.bucket_name = bucket_name
        self.menu = {
            1:("Get the EC2 instances", self.get_instances),
            2:("Start EC2 instances", lambda: self._execute_operation(operation='start')),
            3:("Stop EC2 instances", lambda: self._execute_operation(operation='stop')),
            4:("Terminate EC2 instances", lambda: self._execute_operation(operation='terminate')),
            5:("Reboot EC2 instances", lambda: self._execute_operation(operation='reboot')),
            0:("Exit", self.exit)
        }
        #tworzenie clienta dla uslugi compute

        self.client = boto3.client('ec2', self.region)

        #tworzenie clienta dla uslugi sts do pobierania informacji o tozsamosci uzytkownika
        self.client_sts = boto3.client('sts', self.region)
        

        
        self.client_s3 = boto3.client('s3', self.region)

    def get_instances(self):

        try:
            response = self.client.describe_instances()
            self.instance_ids = []
            self.selected_instances = []
            #print(response)
            for reservation in response['Reservations']:
                for instance in reservation['Instances']:
                    if instance:
                        self.instance_ids.append(instance['InstanceId'])
                        print(f"Instance ID: {instance['InstanceId']}")
                        print(f"    Instance type: {instance['InstanceType']}")
                        print(f"    Instance state name:{instance['State']['Name']}\n      Instance state code: {instance['State']['Code']}")
                        print(f"    Launch time: {instance['LaunchTime']}")
                        privip = instance.get('PrivateIpAddress', 'N/A')
                        if privip == 'N/A':
                            print("    Private IP: N/A (Instance may not have a private IP address assigned)")
                        else:
                            print(f"    Private IP: {privip}")
                                                
                        print(f"    Availability Zone: {instance['Placement']['AvailabilityZoneId']}")
                        sgs = instance.get('SecurityGroups', [])
                        if sgs:
                            sg_str = ', '.join(f"{sg.get('GroupName', '-') } ({sg.get('GroupId', '-')})" for sg in sgs)
                        else:
                            sg_str = 'None'
                        print(f"    Security groups: {sg_str}")
                        print(f"    Platform: {instance['PlatformDetails']}")
                        print(f"    Monitoring: {instance['Monitoring']['State']}")
                    else:
                        print("No instances found.")
            print(f"List of all instance: {self.instance_ids}") 
            return self.instance_ids
        
        except botocore.exceptions.ClientError as e:
            print(f"An error occurred: {e.response['Error']['Message']}")
            print(f"Error code: {e.response['Error']['Code']}")
            return []
        
        except botocore.exceptions.NoCredentialsError:
            print("AWS credentials not found. Please configure your AWS credentials.")
            return []
        
        except botocore.exceptions.EndpointConnectionError as e:
            print(f"Could not connect to the endpoint: {e}")
            print("Please check your network connection and AWS region configuration.")
            return []

    def select_instances(self):
        if not self.instance_ids:
            print("No instances available. Please get instances first.")
            return []
        
        print("Available instance IDs:")
        for idx, instance_id in enumerate(self.instance_ids, start=1):
            print(f"{idx}. {instance_id}")
        
        selected_indices = input("Enter the numbers of the instances you want to select (comma-separated): ")
        try:
            selected_indices = [int(i.strip()) for i in selected_indices.split(',')]
            self.selected_instances = [self.instance_ids[i-1] for i in selected_indices if 0 < i <= len(self.instance_ids)]
            print(f"Selected instance IDs: {self.selected_instances}")
            return self.selected_instances
        except (ValueError, IndexError):
            print("Invalid input. Please enter valid numbers corresponding to the instance IDs.")
            return []


    def _execute_operation(self, operation):
            # refresh instance list first so operations use up-to-date IDs
            if operation not in ('start', 'stop', 'reboot', 'terminate'):
                print("Invalid operation. Please choose from: start, stop, reboot, terminate.")
                return

            self.instance_ids = self.get_instances()

            # map to callables so we don't execute requests when building the dict
            operations = {
                'start': lambda: self.client.start_instances(InstanceIds=self.instance_ids),
                'stop': lambda: self.client.stop_instances(InstanceIds=self.instance_ids),
                'reboot': lambda: self.client.reboot_instances(InstanceIds=self.instance_ids),
                'terminate': lambda: self.client.terminate_instances(InstanceIds=self.instance_ids)
            }

            choice = input(f"Do you want to select (s)pecific instances or (all) instances to {operation}? (s/all): ")

            if choice.lower() == 'all':
                print(f"{operation.capitalize()}ing ALL instances? Please confirm.")
                if self.confirm_operation():

                    try:
                        response = operations[operation]()
                    except botocore.exceptions.ClientError as e:
                        print(f"An error occurred: {e.response['Error']['Message']}")
                        print(f"Error code: {e.response['Error']['Code']}")
                        print(f"Failed to {operation} all instances.")
                        return
                    
                    key = f"{operation.capitalize()}ingInstances"
                    instances = response.get(key, [])
                    if instances:
                        for instance in instances:
                            self.print_instance_state(instance)
                    else:
                        http_status = response.get('ResponseMetadata', {}).get('HTTPStatusCode')
                        if http_status == 200:
                            print(f"All instances {operation}ed successfully.")
                        else:
                            print(f"Failed to {operation} all instances. HTTP status code: {http_status}")

            elif choice.lower() == 's':
                self.instance_ids = self.select_instances()
                if not self.instance_ids:
                    return
                if self.confirm_operation():
                    try:
                        response = operations[operation]()
                    except botocore.exceptions.ClientError as e:
                        print(f"An error occurred: {e.response['Error']['Message']}")
                        print(f"Error code: {e.response['Error']['Code']}")
                        print(f"Failed to {operation} selected instances.")
                        return
                    key = f"{operation.capitalize()}ingInstances"
                    instances = response.get(key, [])
                    if instances:
                        for instance in instances:
                            self.print_instance_state(instance)
                    else:
                        http_status = response.get('ResponseMetadata', {}).get('HTTPStatusCode')
                        if http_status == 200:
                            print(f"Instance {self.instance_ids[0]} {operation}ed successfully.")
                        else:
                            print(f"Failed to {operation} instance {self.instance_ids[0]}. HTTP status code: {http_status}")
            self._write_log(operation, instances, status="Success", error=None)


    def _write_log(self, operation, instances, status, error = None):

        log = []
        filename = f"logs/ec2_operations_{datetime.now().strftime('%Y-%m-%d')}.json"  #nazwa pliku logu z datą
        #proba pobrania istniejącego pliku logu z S3, jeśli nie istnieje, zostanie utworzony nowy plik
        log_entry = {
                        "operation": operation,
                        "level": "INFO",
                        "message": f"{operation} operation completed successfully.",
                        "timestamp": datetime.now().isoformat(),
                        "instances": self.instance_ids if self.instance_ids else "All",
                        "user_arn": self.client_sts.get_caller_identity().get("Arn", "Unknown"),
                        "account_id": self.client_sts.get_caller_identity().get("Account", "Unknown"),
                        "status": "Success"
                        }
        try:
            #get the file
            file_obj = self.client_s3.get_object(Bucket=self.bucket_name, Key=filename)
            if file_obj['ResponseMetadata']['HTTPStatusCode'] == 200: #plik istnieje, odczytujemy jego zawartość
                   
                #read the content of a file
                file_content = file_obj['Body'].read().decode('utf-8') 
                print(file_content)

                log = json.loads(file_content) #nadpisjemy log=[] tylko jeśli plik istnieje, jeśli nie istnieje to zostanie utworzony nowy plik z logiem zawierającym tylko aktualną operację
                
                log.append(log_entry)

        except botocore.exceptions.ClientError as e:
            code = e.response['Error']['Code']
            if code == 'NoSuchKey':
            # oczekiwana sytuacja - nowy dzień, pusta lista
                log = []
            elif code == 'AccessDenied':
                print(f"AWS error: {e.response['Error']['Message']}")
            else:
                print(f"Unexpected error: {e.response['Error']['Message']}")
                 
        #uzywamy put_object bo jest prostszy do nadpisywania całego pliku, lepszy dla mniejszych plików logu, 
        # a w naszym przypadku chcemy dopisać nowy log do istniejącego pliku, 
        # dlatego najpierw pobieramy zawartość pliku, dopisujemy nowy log i ponownie zapisujemy do S3
        self.client_s3.put_object(Bucket=self.bucket_name, Key=filename, Body=json.dumps(log)) 
        #zapis logu do S3, jeśli plik nie istnieje, zostanie utworzony nowy, 
        # jeśli istnieje to zostanie nadpisany, dlatego najpierw pobieramy zawartość pliku, 
        # a następnie dopisujemy nowy log i ponownie zapisujemy do S3    


    def print_instance_state(self, instance):
            print(f"Instance Id: {instance['InstanceId']}")
            print(f"Previous state code: {instance['PreviousState']['Code']}")
            print(f"Previous state name: {instance['PreviousState']['Name']}")
            print(f"Current state code: {instance['CurrentState']['Code']}")
            print(f"Current state name: {instance['CurrentState']['Name']}")

    def confirm_operation(self):
        
        while True:
            message = input(f"Please confirm operation on instance Ids: {self.instance_ids} (yes/no)")
            if message == 'yes':
                return True
                
            elif message == 'no':
                print("Operation interrupted")
                return False
            else:
                print("Please provide valid response")
                continue


       #show menu 
    def show_menu(self):
        print("\n" + "="*30)
        print("   EC2 MANAGER    ")
        print("="*30)
        for key, (description,_) in self.menu.items():
            print(f"{key}. {description}")
        print("="*30)
 
    
    #program exit
    def exit(self):     
        print("👋Good Bye!")
        import sys
        sys.exit(0)


    #program run
    def run(self):
        """Main loop"""

        print("\nWelcome!")

        while True:
            self.show_menu()

            try:
                choice = int(input("\n Choose an option: "))

                #check if option exist:
                if choice not in self.menu:
                    print("Invalid! Choose from menu")
                    continue
                #exit
                if choice == 0:
                    print("\n Good Bye")
                    break

                #run selected method
                description, method = self.menu[choice]
                if method:
                    method()
            except ValueError:
                print("Choose correct number from menu")

            except KeyboardInterrupt:
                print("\n\n 👋Keyboard interrupt. Good Bye")
                break

if __name__ == "__main__":
    ec2manager = EC2Manager('eu-central-1') 
    ec2manager.run()