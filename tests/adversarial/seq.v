module seqs(input a, output reg y);
  initial y = 1'b1;
  always @(posedge a) y <= 1'b0;
endmodule
