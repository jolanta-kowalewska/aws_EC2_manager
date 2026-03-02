import boto3

class EC2Manager:
    
    def __init__(self, region_name):
        self.region = region_name
        self.instance_ids = []
        self.menu = {
            1:("Get the EC2 instances", self.get_instances),
            2:("Stop EC2 instances", self.stop_instances),
            3:("Terminate EC2 instances", self.terminate_instances),
            0:("Exit", self.exit)
        }
        #tworzenie clienta dla uslugi compute
        self.client = boto3.client('ec2', self.region)
    
    def get_instances(self):
        response = self.client.describe_instances()
        self.instance_ids = []
        for reservation in response['Reservations']:
            for instance in reservation['Instances']:
               self.instance_ids.append(instance['InstanceId'])
        print(f"List of all instance: {self.instance_ids}")
        return self.instance_ids
    
    def stop_instances(self):
        instance_ids = self.get_instances()  # zawsze świeże dane
        if self.confirm_operation():
            response = self.client.stop_instances(InstanceIds = instance_ids)
            for instance in response['StoppingInstances']:            
                self.print_instance_state(instance)
        
    
    def terminate_instances(self):
        instance_ids = self.get_instances()  # zawsze świeże dane
        if self.confirm_operation():
            response = self.client.terminate_instances(InstanceIds = instance_ids)
            for instance in response['TerminatingInstances']:            
                self.print_instance_state(instance)
        
    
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

    def print_instance_state(self, instance):
            print(f"Instance Id: {instance['InstanceId']}")
            print(f"Previous state code: {instance['PreviousState']['Code']}")
            print(f"Previous state name: {instance['PreviousState']['Name']}")
            print(f"Current state code: {instance['CurrentState']['Code']}")
            print(f"Current state name: {instance['CurrentState']['Name']}")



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
    ec2manager = EC2Manager('eu-north-1') 
    ec2manager.run()